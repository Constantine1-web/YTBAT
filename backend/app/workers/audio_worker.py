"""Audio Worker: voice narration synthesis, rights-verified background music selection, and sidechain ducking."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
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
from app.providers.interfaces import VoiceGenResult
from app.providers.storage_r2 import get_storage_provider
from app.workers.niche_blueprint import get_channel_niche_blueprint

BEAT_PROSODY_PROFILE: tuple[tuple[str, str, float, float, float], ...] = (
    # (field_name, beat_label, rate_mult, pitch_offset_st, trailing_pause_sec)
    ("hook", "hook", 1.05, 0.7, 0.30),
    ("context", "context", 1.00, 0.0, 0.22),
    ("development", "development", 1.02, 0.2, 0.22),
    ("supporting_facts", "supporting_facts", 0.98, -0.3, 0.28),
    ("conclusion", "conclusion", 0.95, -0.7, 0.12),
)


def synthesize_expressive_narration(
    *,
    provider,
    script: ScriptVersion,
    voice_name: str,
    speaking_rate: float,
    pitch: float,
    pronunciation_notes: dict | None,
    ffmpeg_bin: str = "ffmpeg",
) -> tuple[VoiceGenResult, dict]:
    """Synthesize beat-by-beat with dynamic emotion/pacing + studio vocal mastering chain."""
    if getattr(provider, "is_mock", False) or shutil.which(ffmpeg_bin) is None:
        spoken_text = apply_pronunciation_notes(script.full_narration, pronunciation_notes)
        res = provider.synthesize(
            text=spoken_text,
            voice_name=voice_name,
            speaking_rate=speaking_rate,
            pitch=pitch,
        )
        return res, {"mode": "single_pass", "beats": 1}

    beats: list[tuple[str, str, float, float, float]] = []
    for field_name, label, r_mult, p_delta, pause_sec in BEAT_PROSODY_PROFILE:
        raw_val = re.sub(r"\s+", " ", str(getattr(script, field_name, "") or "")).strip()
        if not raw_val:
            continue
        if raw_val[-1] not in ".?!:…—\"'”":
            raw_val += "."
        clean_txt = apply_pronunciation_notes(raw_val, pronunciation_notes)
        beats.append((label, clean_txt, r_mult, p_delta, pause_sec))

    # Fallback if script wasn't populated cleanly across individual beats
    if len(beats) < 2:
        spoken_text = apply_pronunciation_notes(script.full_narration, pronunciation_notes)
        res = provider.synthesize(
            text=spoken_text,
            voice_name=voice_name,
            speaking_rate=speaking_rate,
            pitch=pitch,
        )
        return res, {"mode": "single_pass", "beats": 1}

    with tempfile.TemporaryDirectory(prefix="ytbat_prosody_") as tmp:
        tmp_dir = Path(tmp)
        beat_files: list[Path] = []
        locked_model = ""
        resolved_provider = provider.provider_name
        total_chars = 0
        total_est_dur = 0.0

        # Lock to whichever concrete provider succeeds on Beat 1 (Hook) so all beats share one identical voice!
        active_provider = provider
        for idx, (label, b_text, r_mult, p_delta, pause_sec) in enumerate(beats):
            b_rate = max(0.82, min(1.25, float(speaking_rate) * r_mult))
            b_pitch = max(-3.0, min(3.0, float(pitch) + p_delta))
            res_beat = active_provider.synthesize(
                text=b_text,
                voice_name=voice_name,
                speaking_rate=b_rate,
                pitch=b_pitch,
            )
            if idx == 0:
                resolved_provider = res_beat.provider or active_provider.provider_name
                locked_model = res_beat.model or voice_name
                # Unwrap ResilientVoiceProvider after Beat 1 succeeds so Beat 2..5 stay on the EXACT same engine & speaker
                for sub in getattr(active_provider, "providers", []) or []:
                    if getattr(sub, "provider_name", None) == resolved_provider:
                        active_provider = sub
                        break

            raw_ext = "wav" if "wav" in (res_beat.mime_type or "").lower() else "mp3"
            seg_raw = tmp_dir / f"beat_{idx:02d}_{label}.{raw_ext}"
            seg_raw.write_bytes(res_beat.audio_bytes)
            seg_padded = tmp_dir / f"beat_{idx:02d}_pad.wav"
            # Convert cleanly to 48kHz mono PCM + append natural calibrated breathing pause via apad
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-i",
                    str(seg_raw),
                    "-af",
                    f"aresample=48000,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=mono,apad=pad_dur={pause_sec:.2f}",
                    "-ar",
                    "48000",
                    "-ac",
                    "1",
                    "-c:a",
                    "pcm_s16le",
                    str(seg_padded),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            beat_files.append(seg_padded)
            total_chars += res_beat.character_count
            total_est_dur += float(res_beat.duration_sec or 0.0) + pause_sec

        # Stitch beats + apply broadcast warmth EQ & dynamic smoothing
        master_wav = tmp_dir / "master_expressive.wav"
        cmd = [ffmpeg_bin, "-y"]
        for bf in beat_files:
            cmd.extend(["-i", str(bf)])
        n = len(beat_files)
        inputs_tag = "".join(f"[{i}:a]" for i in range(n))
        master_filter = (
            f"{inputs_tag}concat=n={n}:v=0:a=1,"
            f"highpass=f=75,lowshelf=g=2.5:f=140,treble=g=1.5:f=6000,"
            f"acompressor=threshold=-18dB:ratio=3:attack=8:release=120,"
            f"loudnorm=I=-16:TP=-1.5:LRA=8[vout]"
        )
        cmd.extend(
            [
                "-filter_complex",
                master_filter,
                "-map",
                "[vout]",
                "-ar",
                "48000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(master_wav),
            ]
        )
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        final_res = VoiceGenResult(
            audio_bytes=master_wav.read_bytes(),
            mime_type="audio/wav",
            character_count=total_chars,
            duration_sec=max(1.0, total_est_dur),
            provider=resolved_provider,
            model=locked_model or voice_name,
            is_mock=False,
        )
        return final_res, {
            "mode": "expressive_beat_prosody",
            "beats": len(beats),
            "locked_provider": resolved_provider,
            "locked_voice": locked_model,
        }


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
        voice_profile = channel.default_voice_profile or {}
        raw_pref_provider = str(voice_profile.get("provider") or "").strip().lower()
        provider_override = (
            raw_pref_provider
            if raw_pref_provider in {"kokoro_tts", "cloudflare_aura", "elevenlabs_free", "edge_tts", "google_cloud_tts"}
            else None
        )
        from app.cost.hooks import ProviderCostHooks

        char_count = len(script.full_narration)
        voice_hooks = ProviderCostHooks(
            db=self.db,
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            operation_type="voice_narration",
            expected_units=char_count,
            scope=f"narration_{production.id}",
            is_mock=self.use_mock,
            record_ledger=False,
        )
        provider = get_voice_provider(
            settings=effective_settings,
            use_mock=self.use_mock,
            provider_override=provider_override,
            db=self.db,
            owner_user_id=production.owner_user_id,
            cost_hooks=voice_hooks,
        )
        voice_name = str(voice_profile.get("voice_name", self.settings.kokoro_voice))
        speaking_rate = float(voice_profile.get("speaking_rate", 1.0))
        pitch = float(voice_profile.get("pitch", 0.0))

        # Preflight canonical model_name (NOT voice_name!) before any synthesis starts
        estimate = cost_engine.check_preflight_budget(
            owner_user_id=production.owner_user_id,
            provider=provider.provider_name,
            model=provider.model_name,
            operation_type="voice_narration",
            expected_units=char_count,
            production_id=production.id,
            is_mock=provider.is_mock,
        )

        import os

        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="AUDIO_PRODUCTION",
            provider=provider.provider_name,
            model=provider.model_name,
            status="running",
            input_summary={
                "char_count": char_count,
                "voice_name": voice_name,
                "output_format": getattr(production, "output_format", "shorts_9x16"),
                "render_mode": "mock" if provider.is_mock else "live",
                "host_profile": {"cpu_count": os.cpu_count() or 1},
            },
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
            # Commit before slow neural TTS synthesis so pooled SSL connections aren't held open mid-transaction
            self.db.commit()

            voice_res, prosody_meta = synthesize_expressive_narration(
                provider=provider,
                script=script,
                voice_name=voice_name,
                speaking_rate=speaking_rate,
                pitch=pitch,
                pronunciation_notes=script.pronunciation_notes,
                ffmpeg_bin=self.settings.ffmpeg_bin,
            )
            actual_voice_provider = voice_res.provider or provider.provider_name
            actual_voice_model = voice_res.model or voice_name

            rights = AssetRights(
                owner_user_id=production.owner_user_id,
                source_type="ai_generated",
                licensor_name=actual_voice_provider,
                license_name=f"Expressive AI voice narration ({actual_voice_provider}:{actual_voice_model})",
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
                provider=actual_voice_provider,
                model=actual_voice_model,
                is_intermediate=True,
                expires_at=datetime.now(timezone.utc) + timedelta(days=self.settings.intermediate_retention_days),
                ffprobe_metadata={"prosody": prosody_meta},
            )
            self.db.add(narration_asset)
            self.db.flush()

            gen_job.provider = actual_voice_provider
            gen_job.model = actual_voice_model
            gen_job.status = "completed"
            gen_job.output_asset_id = narration_asset.id
            gen_job.completed_at = datetime.now(timezone.utc)

            if voice_hooks.last_reservation_id is not None:
                cost_engine.settle_reservation(
                    voice_hooks.last_reservation_id,
                    actual_units=char_count,
                    generation_job_id=gen_job.id,
                    record_ledger=False,
                )

            settled_est = voice_hooks.last_estimate or estimate
            cost_engine.record_usage(
                owner_user_id=production.owner_user_id,
                production_id=production.id,
                generation_job_id=gen_job.id,
                provider=actual_voice_provider,
                model=actual_voice_model,
                operation_type="voice_narration",
                usage_units=char_count,
                unit_type="character",
                estimated_cost_usd=settled_est.estimated_cost_usd,
                credit_bucket=settled_est.credit_bucket,
                is_estimated=settled_est.is_estimated,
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

            run.provider = actual_voice_provider
            run.model = actual_voice_model
            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            if run.started_at is not None:
                s_dt = run.started_at.replace(tzinfo=timezone.utc) if run.started_at.tzinfo is None else run.started_at
                run.duration_ms = max(1, int(round((run.completed_at - s_dt).total_seconds() * 1000)))
            run.input_summary = {
                **(run.input_summary or {}),
                "audio_duration_sec": round(actual_narr_dur, 3),
            }
            run.output_summary = {
                "narration_asset_id": str(narration_asset.id),
                "mixed_asset_id": str(mixed_asset.id if mixed_asset else narration_asset.id),
                "music_used": str(music_track.id) if music_track else None,
                "music_fetch_warning": music_fetch_warning,
                "actual_duration_sec": round(actual_narr_dur, 3),
                "voice_name": voice_name,
            }
            self.db.commit()
            return mixed_asset or narration_asset
        except Exception as exc:
            try:
                self.db.rollback()
                failed_run = self.db.get(AgentRun, run.id)
                if failed_run is not None:
                    failed_run.status = "failed"
                    failed_run.completed_at = datetime.now(timezone.utc)
                    failed_run.error_message = str(exc)
                    self.db.commit()
            except Exception:
                self.db.rollback()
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
