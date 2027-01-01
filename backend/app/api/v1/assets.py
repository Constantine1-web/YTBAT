"""Media assets, curated licensed music library, and hardened asset downloads/uploads."""

import hashlib
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.core.exceptions import RightsVerificationError
from app.db.models import AssetRights, MediaAsset
from app.db.session import get_db
from app.providers.storage_r2 import get_storage_provider

router = APIRouter(prefix="/assets", tags=["assets"])

MAX_MUSIC_UPLOAD_BYTES = 35 * 1024 * 1024
ALLOWED_MUSIC_EXTENSIONS = {".mp3", ".ogg", ".wav", ".flac"}
ALLOWED_MUSIC_MIMES = {
    "audio/mpeg",
    "audio/mp3",
    "audio/ogg",
    "application/ogg",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/flac",
    "audio/x-flac",
}


class OnlineMusicFetchRequest(BaseModel):
    """Strict validated schema for fetching a cleared royalty-free track by URL."""

    id: str | None = Field(default=None, max_length=200)
    title: str = Field(min_length=1, max_length=240)
    creator: str | None = Field(default=None, max_length=160)
    license: str = Field(min_length=1, max_length=40)
    license_version: str | None = Field(default="", max_length=40)
    license_url: str | None = Field(default=None, max_length=500)
    url: str = Field(min_length=8, max_length=1000)
    foreign_landing_url: str | None = Field(default=None, max_length=1000)
    source: str = Field(default="openverse", max_length=64)
    duration: int | None = Field(default=0, ge=0, le=3_600_000)
    attribution: str | None = Field(default=None, max_length=500)


async def _read_upload_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Read an UploadFile in bounded chunks so oversized uploads fail before exhausting RAM."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _detect_audio_magic(raw: bytes) -> tuple[str, str] | None:
    """Verify binary magic bytes match MP3, OGG, WAV, or FLAC audio."""
    if len(raw) < 12:
        return None
    if raw[:3] == b"ID3" or (raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0):
        return ".mp3", "audio/mpeg"
    if raw[:4] == b"OggS":
        return ".ogg", "audio/ogg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WAVE":
        return ".wav", "audio/wav"
    if raw[:4] == b"fLaC":
        return ".flac", "audio/flac"
    return None


@router.get("/music-library")
def list_licensed_music(
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[dict]:
    tracks = list(
        db.scalars(
            select(MediaAsset).where(
                MediaAsset.owner_user_id == owner.user_id,
                MediaAsset.asset_type == "music_track",
            )
        )
    )
    out = []
    for t in tracks:
        rights = db.get(AssetRights, t.rights_id)
        out.append(
            {
                "id": str(t.id),
                "storage_key": t.storage_key,
                "mime_type": t.mime_type,
                "file_size_bytes": t.file_size_bytes,
                "source_type": rights.source_type if rights else None,
                "license_name": rights.license_name if rights else None,
                "licensor_name": rights.licensor_name if rights else None,
                "commercial_use_allowed": rights.commercial_use_allowed if rights else False,
            }
        )
    return out


@router.post("/music-library")
async def upload_licensed_music(
    file: UploadFile = File(...),
    source_type: str = Form(...),
    license_name: str = Form(...),
    licensor_name: str = Form(""),
    license_url: str = Form(""),
    commercial_use_allowed: bool = Form(True),
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    if source_type not in {"youtube_audio_library", "channel_owned", "explicitly_licensed", "public_domain"}:
        raise RightsVerificationError("Music source_type must be youtube_audio_library, channel_owned, explicitly_licensed, or public_domain.")
    if not commercial_use_allowed:
        raise RightsVerificationError("Refusing to add music track without commercial_use_allowed=true.")

    safe_name = Path(file.filename or "track.mp3").name
    ext = Path(safe_name).suffix.lower()
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if ext and ext not in ALLOWED_MUSIC_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Supported music formats: MP3, OGG, WAV, or FLAC.")
    if content_type and content_type not in ALLOWED_MUSIC_MIMES and content_type != "application/octet-stream":
        raise HTTPException(status_code=400, detail=f"Unsupported audio content type: {content_type}")

    raw = await _read_upload_limited(file, MAX_MUSIC_UPLOAD_BYTES)
    if len(raw) < 128:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty or too small.")
    detected = _detect_audio_magic(raw)
    if detected is None:
        raise HTTPException(status_code=400, detail="File contents do not match a valid MP3, OGG, WAV, or FLAC audio file.")
    norm_ext, norm_mime = detected

    rights = AssetRights(
        owner_user_id=owner.user_id,
        source_type=source_type,
        licensor_name=licensor_name or None,
        license_name=license_name,
        license_url=license_url or None,
        commercial_use_allowed=commercial_use_allowed,
        verified_by_owner=True,
    )
    db.add(rights)
    db.flush()

    storage = get_storage_provider()
    digest = hashlib.sha256(raw).hexdigest()
    stem = Path(safe_name).stem[:60] or "track"
    key = f"music_library/{owner.user_id}/{digest[:12]}_{stem}{norm_ext}"
    storage.save_bytes(key, raw, content_type=norm_mime)

    asset = MediaAsset(
        owner_user_id=owner.user_id,
        rights_id=rights.id,
        asset_type="music_track",
        storage_backend=storage.backend_name,
        storage_key=key,
        mime_type=norm_mime,
        file_size_bytes=len(raw),
        sha256=digest,
        is_intermediate=False,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {"id": str(asset.id), "storage_key": key, "license_name": license_name}


@router.get("/music-library/search-online")
def search_online_royalty_free_music(
    q: str = "dark ambient",
    limit: int = 6,
    use_mock: bool = False,
    _owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Search Openverse Audio API for commercial-use CC0 / CC-BY music tracks."""
    from app.workers.music_fetcher import RoyaltyFreeMusicFetcher

    return RoyaltyFreeMusicFetcher(db, use_mock=use_mock).search_tracks(q, limit=min(15, max(1, limit)))


@router.post("/music-library/fetch-online")
def fetch_online_royalty_free_music(
    payload: OnlineMusicFetchRequest,
    use_mock: bool = False,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict:
    """Download a selected Openverse CC0 / CC-BY track and record its AssetRights license."""
    from app.workers.music_fetcher import RoyaltyFreeMusicFetcher

    asset = RoyaltyFreeMusicFetcher(db, use_mock=use_mock).download_and_register(
        owner_user_id=owner.user_id,
        track=payload.model_dump(),
    )
    rights = db.get(AssetRights, asset.rights_id)
    return {
        "id": str(asset.id),
        "storage_key": asset.storage_key,
        "license_name": rights.license_name if rights else None,
        "attribution_required": rights.attribution_required if rights else False,
        "attribution_text": rights.attribution_text if rights else None,
        "content_id_risk": (rights.evidence_metadata or {}).get("content_id_risk", "low") if rights else "low",
    }


@router.get("/{asset_id}/download")
def download_asset(
    asset_id: UUID,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
):
    asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.owner_user_id == owner.user_id)
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Media asset not found.")
    storage = get_storage_provider()
    if asset.storage_backend == "local":
        path = Path(storage.get_local_path(asset.storage_key))
        if not path.exists():
            raise HTTPException(status_code=404, detail="Media file missing on disk.")
        return FileResponse(path, media_type=asset.mime_type, filename=path.name)
    data = storage.read_bytes(asset.storage_key)
    return Response(content=data, media_type=asset.mime_type)


class AssetPinRequest(BaseModel):
    pinned: bool


class CleanMasterRetentionRequest(BaseModel):
    dry_run: bool = True


@router.patch("/{asset_id}/pin")
def pin_clean_master(
    asset_id: UUID,
    payload: AssetPinRequest,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Pin or unpin a media asset (pinned clean_master artifacts are exempt from retention pruning)."""
    from app.db.models import AuditLog

    asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.owner_user_id == owner.user_id)
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Media asset not found.")
    asset.pinned = bool(payload.pinned)
    db.add(
        AuditLog(
            owner_user_id=owner.user_id,
            actor="owner",
            action="media_asset_pinned" if asset.pinned else "media_asset_unpinned",
            resource_type="media_asset",
            resource_id=str(asset.id),
            details={"asset_type": asset.asset_type, "pinned": asset.pinned},
        )
    )
    db.commit()
    return {"id": str(asset.id), "asset_type": asset.asset_type, "pinned": asset.pinned}


@router.post("/clean-masters/retention-sweep")
def run_clean_master_retention_sweep(
    payload: CleanMasterRetentionRequest | None = None,
    owner: AuthenticatedOwner = Depends(get_current_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Evaluate (dry_run=True default) or execute clean_master retention sweep (30d post-publish / 7d superseded)."""
    from app.workers.retention import sweep_clean_masters

    req = payload or CleanMasterRetentionRequest()
    return sweep_clean_masters(db, dry_run=req.dry_run, owner_user_id=owner.user_id)
