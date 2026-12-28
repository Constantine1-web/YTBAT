"""Audio Worker: voice narration synthesis, rights-verified background music selection, and sidechain ducking."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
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
from app.workers.niche_blueprint import get_channel_niche_blueprint


def build_sidechain_mix_filter(duration_sec: float, music_volume: float = 0.35) -> str:
    """Build FFmpeg filtergraph with true voice-triggered sidechain ducking, music fades, and EBU R128 loudnorm."""
    dur = max(1.0, float(duration_sec))
    fade_in = min(0.45, dur * 0.12)
    fade_out = min(1.20, max(0.30, dur * 0.15))
    fade_out_start = max(0.0, dur - fade_out)
    vol = max(0.12, min(0.45, float(music_volume)))

    return (
        f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,asplit=2[vo][sc];"
        f"[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
        f"afade=t=in:st=0:d={fade_in:.3f},"
        f"afade=t=out:st={fade_out_start:.3f}:d={fade_out:.3f},"
        f"volume={vol:.2f}[bg];"
        f"[bg][sc]sidechaincompress=threshold=0.025:ratio=6:attack=25:release=350:makeup=1[ducked];"
        f"[vo][ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    )


def _looks_like_phonetic_syllable_hack(clean_term: str, guide: str) -> bool:
    """Reject multi-hyphen syllable respellings or multi-word English overrides that degrade neural TTS reading."""
    # Allow clean number/ordinal expansions (e.g. "23rd" -> "Twenty-Third", "B-29" -> "B twenty-nine")
    if any(ch.isdigit() for ch in clean_term) and guide.count("-") <= 1:
        return False
    # Reject multi-hyphen phonetic chains like "em-kay-ul-truh" or "YOU-en KAM-uh-run"
    if guide.count("-") >= 2:
        return True
    # Reject phonetic respellings for ordinary multi-word English phrases (e.g. "Ghost Army": "gohst ahr-mee")
    if " " in clean_term and clean_term.replace(" ", "").isalpha() and ("-" in guide or " " in guide):
        return True
    return False


def apply_pronunciation_notes(narration_text: str, pronunciation_notes: dict | None) -> str:
    """Substitute only clean spoken expansions from pronunciation_notes without mangling normal English prosody."""
    if not narration_text or not isinstance(pronunciation_notes, dict) or not pronunciation_notes:
        return narration_text
    out = narration_text
    # Longest terms first so partial sub-terms don't clobber fuller names
    for term in sorted(pronunciation_notes.keys(), key=lambda t: len(str(t)), reverse=True):
        guide = str(pronunciation_notes.get(term) or "").strip()
        clean_term = str(term).strip()
        if not clean_term or not guide:
            continue
        # Skip raw IPA bracket/slash notations so TTS doesn't read punctuation characters
        if any(ch in guide for ch in "/[]əɪʊæɑɔʃʒθðŋ"):
            continue
        if _looks_like_phonetic_syllable_hack(clean_term, guide):
            continue
        spoken_guide = re.sub(r"\s+", " ", guide.replace("-", " ")).strip()
        if len(spoken_guide) < 2:
            continue
        pattern = re.compile(rf"(?<!\w){re.escape(clean_term)}(?!\w)", flags=re.IGNORECASE)
        out = pattern.sub(spoken_guide, out)
    return out


class AudioWorker:
    """Produces narration audio, validates music rights, links music to production, and mixes with sidechain ducking."""

    worker_name = "audio_worker"

    def __init__(self, db: Session, settings: Settings | None = None, use_mock: bool = False):
        self.db = db
        self.settings = settings or get_settings()
        self.use_mock = use_mock
        self.storage = get_storage_provider(self.settings)

    def _probe_audio_duration(self, path: Path, fallback: float) -> float:
        if shutil.which(self.settings.ffprobe_bin) is None or not path.exists():
            return max(1.0, fallback)
        try:
            res = subprocess.run(
                [
                    self.settings.ffprobe_bin,
                    "-v",
                    "quiet",
                    "-print_format",
                    "json",
                    "-show_format",
                    str(path),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            dur = float(json.loads(res.stdout).get("format", {}).get("duration", 0.0))
            return dur if dur > 0.2 else max(1.0, fallback)
        except Exception:
            return max(1.0, fallback)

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
                select(MediaAsset)
                .where(
                    MediaAsset.owner_user_id == owner_user_id,
                    MediaAsset.asset_type == "music_track",
                )
                .order_by(MediaAsset.created_at.desc())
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
        budget = cost_engine.get_or_create_budget_settings(production.owner_user_id)
        effective_settings = self.settings.model_copy(update={"google_cloud_tts_enabled": bool(budget.tts_enabled)})
        provider = get_voice_provider(settings=effective_settings, use_mock=self.use_mock)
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

            spoken_text = apply_pronunciation_notes(script.full_narration, script.pronunciation_notes)
            voice_res = provider.synthesize(
                text=spoken_text,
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

            actual_narr_dur = self._probe_audio_duration(
                Path(self.storage.get_local_path(storage_key)),
                fallback=float(voice_res.duration_sec),
            )

            narration_asset = MediaAsset(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                rights_id=rights.id,
                asset_type="narration_audio",
                storage_backend=self.storage.backend_name,
                storage_key=storage_key,
                mime_type=voice_res.mime_type,
                file_size_bytes=len(voice_res.audio_bytes),
                duration_sec=Decimal(str(round(actual_narr_dur, 3))),
                sha256=hashlib.sha256(voice_res.audio_bytes).hexdigest(),
                provider=provider.provider_name,
                model=voice_res.model or voice_name,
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
                model=voice_res.model or voice_name,
                operation_type="voice_narration",
                usage_units=char_count,
                unit_type="character",
                estimated_cost_usd=estimate.estimated_cost_usd,
                credit_bucket=estimate.credit_bucket,
                is_estimated=estimate.is_estimated,
            )

            # Respect an explicitly linked music track, else fetch a mood-matched track (rotating away from stale repeats), else library fallback
            music_track: MediaAsset | None = None
            music_fetch_warning: str | None = None
            if production.music_asset_id:
                existing_linked = self.db.get(MediaAsset, production.music_asset_id)
                if existing_linked is not None and existing_linked.asset_type == "music_track":
                    music_track = existing_linked

            if music_track is None:
                from app.workers.music_fetcher import RoyaltyFreeMusicFetcher

                try:
                    music_track = RoyaltyFreeMusicFetcher(
                        self.db, self.settings, use_mock=self.use_mock
                    ).fetch_best_for_production(production, channel=channel, script=script)
                except Exception as mf_exc:
                    music_fetch_warning = f"{type(mf_exc).__name__}: {str(mf_exc)[:200]}"
                    music_track = None

            if music_track is None:
                music_track = self.select_licensed_music(production.owner_user_id)

            # Persist the selected music_asset_id onto the production so Policy Scanner & QA inspect it
            if music_track is not None:
                production.music_asset_id = music_track.id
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
                "music_fetch_warning": music_fetch_warning,
                "actual_duration_sec": round(actual_narr_dur, 3),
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

        narr_dur = self._probe_audio_duration(
            narr_path,
            fallback=float(narration_asset.duration_sec or 15.0),
        )
        channel = self.db.get(ChannelProfile, production.channel_id) if production.channel_id else None
        blueprint = get_channel_niche_blueprint(channel)
        music_vol = float(blueprint["audio_and_sfx"].get("music_volume", 0.35))
        filter_complex = build_sidechain_mix_filter(narr_dur, music_volume=music_vol)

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
            filter_complex,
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

        mixed_dur = self._probe_audio_duration(out_path, fallback=narr_dur)
        mixed = MediaAsset(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            rights_id=music_asset.rights_id,
            asset_type="mixed_audio",
            storage_backend=self.storage.backend_name,
            storage_key=storage_key,
            mime_type="audio/wav",
            file_size_bytes=len(raw),
            duration_sec=Decimal(str(round(mixed_dur, 3))),
            sha256=hashlib.sha256(raw).hexdigest(),
            provider="ffmpeg",
            model="sidechain_duck+loudnorm",
            is_intermediate=True,
            expires_at=datetime.now(timezone.utc) + timedelta(days=self.settings.intermediate_retention_days),
        )
        self.db.add(mixed)
        self.db.flush()
        return mixed
