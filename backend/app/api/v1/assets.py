"""Media assets, curated licensed music library, and asset downloads."""

import hashlib
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedOwner, get_current_owner
from app.core.exceptions import RightsVerificationError
from app.db.models import AssetRights, MediaAsset
from app.db.session import get_db
from app.providers.storage_r2 import get_storage_provider

router = APIRouter(prefix="/assets", tags=["assets"])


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

    raw = await file.read()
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
    safe_name = Path(file.filename or "track.mp3").name
    key = f"music_library/{owner.user_id}/{hashlib.sha256(raw).hexdigest()[:12]}_{safe_name}"
    storage.save_bytes(key, raw, content_type=file.content_type or "audio/mpeg")

    asset = MediaAsset(
        owner_user_id=owner.user_id,
        rights_id=rights.id,
        asset_type="music_track",
        storage_backend=storage.backend_name,
        storage_key=key,
        mime_type=file.content_type or "audio/mpeg",
        file_size_bytes=len(raw),
        sha256=hashlib.sha256(raw).hexdigest(),
        is_intermediate=False,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {"id": str(asset.id), "storage_key": key, "license_name": license_name}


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
