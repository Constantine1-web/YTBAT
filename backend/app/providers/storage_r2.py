"""Cloudflare R2 S3-compatible object storage adapter for production deployments."""

from pathlib import Path
import tempfile

import boto3
from botocore.config import Config

from app.config import Settings, get_settings


class CloudflareR2StorageProvider:
    """Stores media artifacts in Cloudflare R2 via S3-compatible API."""

    backend_name = "r2"

    def __init__(self, settings: Settings | None = None):
        cfg = settings or get_settings()
        if not (cfg.r2_account_id and cfg.r2_access_key_id and cfg.r2_secret_access_key and cfg.r2_bucket_name):
            raise RuntimeError("Cloudflare R2 credentials (R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME) are required.")
        self.bucket_name = cfg.r2_bucket_name
        endpoint_url = f"https://{cfg.r2_account_id}.r2.cloudflarestorage.com"
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=cfg.r2_access_key_id,
            aws_secret_access_key=cfg.r2_secret_access_key,
            config=Config(signature_version="s3v4"),
            region_name="auto",
        )
        self._cache_dir = Path(tempfile.gettempdir()) / "ytbat_r2_cache"
        self._cache_dir.mkdir(parents=True, exist_ok=True)

    def save_bytes(self, storage_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        clean_key = storage_key.lstrip("/")
        self.client.put_object(
            Bucket=self.bucket_name,
            Key=clean_key,
            Body=data,
            ContentType=content_type,
        )
        return clean_key

    def read_bytes(self, storage_key: str) -> bytes:
        clean_key = storage_key.lstrip("/")
        resp = self.client.get_object(Bucket=self.bucket_name, Key=clean_key)
        return resp["Body"].read()

    def get_local_path(self, storage_key: str) -> str:
        clean_key = storage_key.lstrip("/")
        local_target = self._cache_dir / clean_key
        local_target.parent.mkdir(parents=True, exist_ok=True)
        if not local_target.exists():
            local_target.write_bytes(self.read_bytes(clean_key))
        return str(local_target)

    def delete(self, storage_key: str) -> bool:
        clean_key = storage_key.lstrip("/")
        self.client.delete_object(Bucket=self.bucket_name, Key=clean_key)
        return True

    def exists(self, storage_key: str) -> bool:
        clean_key = storage_key.lstrip("/")
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=clean_key)
            return True
        except Exception:
            return False


def get_storage_provider(settings: Settings | None = None):
    cfg = settings or get_settings()
    if cfg.storage_backend == "r2":
        return CloudflareR2StorageProvider(cfg)
    return __import__("app.providers.storage_local", fromlist=["LocalStorageProvider"]).LocalStorageProvider(settings=cfg)
