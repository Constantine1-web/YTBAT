"""Local filesystem storage adapter with intermediate asset retention cleanup."""

from datetime import datetime, timezone
from pathlib import Path

from app.config import Settings, get_settings


class LocalStorageProvider:
    """Stores media artifacts under LOCAL_MEDIA_DIRECTORY during development and testing."""

    backend_name = "local"

    def __init__(self, base_dir: str | Path | None = None, settings: Settings | None = None):
        cfg = settings or get_settings()
        self.base_dir = Path(base_dir) if base_dir is not None else cfg.media_dir_path
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, storage_key: str) -> Path:
        clean_key = storage_key.lstrip("/\\")
        target = (self.base_dir / clean_key).resolve()
        root = self.base_dir.resolve()
        if target != root and root not in target.parents:
            raise ValueError(f"Unsafe storage key path traversal rejected: {storage_key}")
        return target

    def save_bytes(self, storage_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        target = self._resolve_safe(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return storage_key

    def read_bytes(self, storage_key: str) -> bytes:
        target = self._resolve_safe(storage_key)
        return target.read_bytes()

    def get_local_path(self, storage_key: str) -> str:
        return str(self._resolve_safe(storage_key))

    def delete(self, storage_key: str) -> bool:
        target = self._resolve_safe(storage_key)
        if target.exists():
            target.unlink()
            return True
        return False

    def exists(self, storage_key: str) -> bool:
        return self._resolve_safe(storage_key).exists()


def cleanup_expired_intermediates(db, storage=None) -> int:
    """Delete expired intermediate media files across local or R2 storage while preserving final masters."""
    from sqlalchemy import and_, select
    from app.db.models import MediaAsset, Production
    from app.providers.storage_r2 import get_storage_provider

    active_storage = storage or get_storage_provider()
    now = datetime.now(timezone.utc)

    # Collect preserved asset IDs referenced directly on Production masters
    preserved_ids: set = set()
    for prod in db.scalars(select(Production)):
        for col in (
            prod.final_video_asset_id,
            prod.thumbnail_asset_id,
            prod.captions_asset_id,
            prod.music_asset_id,
        ):
            if col is not None:
                preserved_ids.add(col)

    expired = list(
        db.scalars(
            select(MediaAsset).where(
                and_(
                    MediaAsset.is_intermediate.is_(True),
                    MediaAsset.expires_at.is_not(None),
                    MediaAsset.expires_at <= now,
                )
            )
        )
    )
    removed = 0
    for asset in expired:
        if asset.id in preserved_ids:
            continue
        meta = asset.ffprobe_metadata or {}
        if meta.get("pruned_at"):
            continue
        if asset.storage_backend == active_storage.backend_name:
            try:
                if active_storage.exists(asset.storage_key) and active_storage.delete(asset.storage_key):
                    asset.ffprobe_metadata = {**meta, "pruned_at": now.isoformat()}
                    removed += 1
            except Exception:
                continue
    if removed:
        db.commit()
    return removed
