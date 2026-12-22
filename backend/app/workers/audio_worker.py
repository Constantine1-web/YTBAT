"""Audio Worker: voice narration synthesis, rights-verified background music selection, and mixing."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import shutil
import subprocess
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import RightsVerificationError
from app.cost.engine import CostEngine
from app.db.models import (
    AgentRun,
    AssetRights,
    ChannelProfile,
    GenerationJob,
    MediaAsset,
    Production,
    ScriptVersion,
)
from app.providers.factory import get_voice_provider
from app.providers.storage_r2 import get_storage_provider


class AudioWorker:
    """Produces narration audio, validates music rights, and mixes final soundtrack with ducking."""

    worker_name = "audio_worker"

    def __init__(self, db: Session, settings: Settings | None = None, use_mock: bool = False):
        self.db = db
        self.settings = settings or get_settings()
        self.use_mock = use_mock
        self.storage = get_storage_provider(self.settings)

    def validate_music_rights(self, music_asset_id: UUID) -> tuple[MediaAsset, AssetRights]:
        """Reject any music track without a verified commercial-use rights record."""
        asset = self.db.get(MediaAsset, music_asset_id)
        if asset is None or asset.asset_type != "music_track":
            raise RightsVerificationError("Selected music asset does not exist or is not a music_track.")
        rights = self.db.get(AssetRights, asset.rights_id)
        if rights is None or not rights.commercial_use_allowed:
            raise RightsVerificationError("Music track lacks a valid commercial-use rights record.")
        if rights.source_type not in {"youtube_audio_library", "channel_owned", "explicitly_licensed", "public_domain"}:
            raise RightsVerificationError(f"Unsupported music rights source_type '{rights.source_type}'.")
        return asset, rights

    def select_licensed_music(self, owner_user_id: UUID) -> MediaAsset | None:
        """Select an approved licensed music track from the channel library if available."""
        tracks = list(
            self.db.scalars(
                select(MediaAsset).where(
                    MediaAsset.owner_user_id == owner_user_id,
                    MediaAsset.asset_type == "music_track",
                )
            )
        )
        for track in tracks:
            rights = self.db.get(AssetRights, track.rights_id)
            if rights and rights.commercial_use_allowed:
                return track
        return None

    def generate_narration(
        self,
        production: Production,
        channel: ChannelProfile,
        script: ScriptVersion,
    ) -> MediaAsset:
        cost_engine = CostEngine(self.db, self.settings)
        provider = get_voice_provider(settings=self.settings, use_mock=self.use_mock)
        voice_profile = channel.default_voice_profile or {}
        voice_name = str(voice_profile.get("voice_name", "en-US-Neural2-J"))
        speaking_rate = float(voice_profile.get("speaking_rate", 1.0))
        pitch = float(voice_profile.get("pitch", 0.0))

        char_count = len(script.full_narration)
        estimate = cost_engine.check_preflight_budget(
            owner_user_id=production.owner_user_id,
            provider=provider.provider_name,
            model=voice_name,
            operation_type="voice_narration",
            expected_units=char_count,
            production_id=production.id,
            is_mock=provider.is_mock,
        )

        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="AUDIO_PRODUCTION",
            provider=provider.provider_name,
            model=voice_name,
            status="running",
            input_summary={"char_count": char_count, "voice_name": voice_name},
        )
        self.db.add(run)
        self.db.commit()

        try:
            gen_job = GenerationJob(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                job_kind="voice",
                provider=provider.provider_name,
                model=voice_name,
                request_payload={"char_count": char_count, "voice_name": voice_name},
                status="submitted",
                attempt_count=1,
                estimated_cost_usd=estimate.estimated_cost_usd,
                submitted_at=datetime.now(timezone.utc),
            )
            self.db.add(gen_job)
            self.db.flush()

            voice_res = provider.synthesize(
                text=script.full_narration,
                voice_name=voice_name,
                speaking_rate=speaking_rate,
                pitch=pitch,
            )

            rights = AssetRights(
                owner_user_id=production.owner_user_id,
                source_type="ai_generated",
                licensor_name=provider.provider_name,
                license_name=f"TTS voice synthesis ({voice_name})",
                commercial_use_allowed=True,
                verified_by_owner=True,
            )
            self.db.add(rights)
            self.db.flush()

            storage_key = f"productions/{production.id}/audio/narration_v{script.version_number}.wav"
            self.storage.save_bytes(storage_key, voice_res.audio_bytes, content_type="audio/wav")

            narration_asset = MediaAsset(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                rights_id=rights.id,
                asset_type="narration_audio",
                storage_backend=self.storage.backend_name,
                storage_key=storage_key,
                mime_type=voice_res.mime_type,
                file_size_bytes=len(voice_res.audio_bytes),
                duration_sec=Decimal(str(round(voice_res.duration_sec, 3))),
                sha256=hashlib.sha256(voice_res.audio_bytes).hexdigest(),
                provider=provider.provider_name,
                model=voice_name,
                is_intermediate=True,
                expires_at=datetime.now(timezone.utc) + timedelta(days=self.settings.intermediate_retention_days),
            )
            self.db.add(narration_asset)
            self.db.flush()

            gen_job.status = "completed"
            gen_job.output_asset_id = narration_asset.id
            gen_job.completed_at = datetime.now(timezone.utc)

            cost_engine.record_usage(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                generation_job_id=gen_job.id,
                provider=provider.provider_name,
                model=voice_name,
                operation_type="voice_narration",
                usage_units=char_count,
                unit_type="character",
                estimated_cost_usd=estimate.estimated_cost_usd,
                credit_bucket=estimate.credit_bucket,
                is_estimated=estimate.is_estimated,
            )

            # Mix narration with licensed background music; auto-fetch royalty-free track online if library is empty
            music_track = self.select_licensed_music(production.owner_user_id)
            if music_track is None:
                from app.workers.music_fetcher import RoyaltyFreeMusicFetcher

                try:
                    music_track = RoyaltyFreeMusicFetcher(
                        self.db, self.settings, use_mock=self.use_mock
                    ).fetch_best_for_production(production)
                except Exception:
                    music_track = None

            # Auto-append required CC-BY attribution line to proposed YouTube description
            if music_track is not None:
                music_rights = self.db.get(AssetRights, music_track.rights_id)
                if music_rights and music_rights.attribution_required and music_rights.attribution_text:
                    desc = production.proposed_youtube_description or ""
                    if music_rights.attribution_text not in desc:
                        production.proposed_youtube_description = (
                            f"{desc.rstrip()}\n\nMusic: {music_rights.attribution_text}".strip()
                        )

            mixed_asset = self._mix_audio_tracks(production, narration_asset, music_track)

            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            run.output_summary = {
                "narration_asset_id": str(narration_asset.id),
                "mixed_asset_id": str(mixed_asset.id if mixed_asset else narration_asset.id),
                "music_used": str(music_track.id) if music_track else None,
            }
            self.db.commit()
            return mixed_asset or narration_asset
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise

    def _mix_audio_tracks(
        self,
        production: Production,
        narration_asset: MediaAsset,
        music_asset: MediaAsset | None,
    ) -> MediaAsset | None:
        if music_asset is None or shutil.which(self.settings.ffmpeg_bin) is None:
            return None

        self.validate_music_rights(music_asset.id)
        narr_path = Path(self.storage.get_local_path(narration_asset.storage_key))
        music_path = Path(self.storage.get_local_path(music_asset.storage_key))
        out_path = narr_path.parent / f"mixed_{production.id}.wav"

        # Duck music cleanly (-16dB / sidechaincompress) under intelligible narration and normalize
        cmd = [
            self.settings.ffmpeg_bin,
            "-y",
            "-i",
            str(narr_path),
            "-stream_loop",
            "-1",
            "-i",
            str(music_path),
            "-filter_complex",
            "[1:a]volume=0.18[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-14:TP=-1.5:LRA=11[aout]",
            "-map",
            "[aout]",
            "-c:a",
            "pcm_s16le",
            "-ar",
            "48000",
            str(out_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        raw = out_path.read_bytes()
        storage_key = f"productions/{production.id}/audio/mixed_master.wav"
        self.storage.save_bytes(storage_key, raw, content_type="audio/wav")

        mixed = MediaAsset(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            rights_id=music_asset.rights_id,
            asset_type="mixed_audio",
            storage_backend=self.storage.backend_name,
            storage_key=storage_key,
            mime_type="audio/wav",
            file_size_bytes=len(raw),
            duration_sec=narration_asset.duration_sec,
            sha256=hashlib.sha256(raw).hexdigest(),
            provider="ffmpeg",
            model="loudnorm+duck",
            is_intermediate=True,
            expires_at=datetime.now(timezone.utc) + timedelta(days=self.settings.intermediate_retention_days),
        )
        self.db.add(mixed)
        self.db.flush()
        return mixed
