"""FFmpeg Editing Worker: automated 9:16 1080x1920 30FPS assembly, FFprobe inspection, and thumbnails."""

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import (
    AgentRun,
    AssetRights,
    MediaAsset,
    Production,
    ProductionScene,
)
from app.providers.storage_r2 import get_storage_provider


class EditingWorker:
    """Assembles scenes, narration, captions, and color grade into a 1080x1920 30FPS H.264/AAC MP4."""

    worker_name = "editing_worker"

    def __init__(self, db: Session, settings: Settings | None = None):
        self.db = db
        self.settings = settings or get_settings()
        self.storage = get_storage_provider(self.settings)

    def probe_media(self, file_path: Path) -> dict:
        """Inspect media container and streams via FFprobe."""
        if shutil.which(self.settings.ffprobe_bin) is None:
            raise RuntimeError("ffprobe binary is not installed or not on PATH.")
        cmd = [
            self.settings.ffprobe_bin,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(file_path),
        ]
        res = subprocess.run(cmd, check=True, capture_output=True, text=True)
        return json.loads(res.stdout)

    def _prepare_scene_clip(self, scene: ProductionScene, asset: MediaAsset | None, work_dir: Path) -> Path:
        """Normalize each scene asset (video, image, or fallback card) into 1080x1920 30fps H.264 segment."""
        clip_out = work_dir / f"norm_scene_{scene.scene_number:02d}.mp4"
        dur = max(1.5, float(scene.duration_sec))
        ffmpeg = self.settings.ffmpeg_bin

        src_path = Path(self.storage.get_local_path(asset.storage_key)) if asset else None
        is_image = asset is not None and asset.asset_type == "scene_image"
        is_valid_video = (
            asset is not None
            and asset.asset_type in {"scene_video", "stock_video"}
            and src_path is not None
            and src_path.exists()
            and src_path.stat().st_size > 256
            and not src_path.read_bytes()[:16].startswith(b"MOCK_MP4")
        )

        vf_vertical = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p"

        if is_image and src_path and src_path.exists():
            # Apply smooth centered Ken Burns zoompan motion to still AI images / diagrams / maps.
            # Do NOT pass -loop 1 with zoompan d={frames}, which resets zoom per frame and multiplies encode work.
            frames = max(1, int(round(dur * 30)))
            cmd = [
                ffmpeg,
                "-y",
                "-i",
                str(src_path),
                "-vf",
                f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,zoompan=z='min(zoom+0.0008,1.08)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,format=yuv420p",
                "-t",
                f"{dur:.2f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(clip_out),
            ]
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            return clip_out

        if is_valid_video:
            cmd = [
                ffmpeg,
                "-y",
                "-i",
                str(src_path),
                "-vf",
                vf_vertical,
                "-t",
                f"{dur:.2f}",
                "-r",
                "30",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(clip_out),
            ]
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            return clip_out

        # Fallback procedural slate card (e.g., when mock video bytes were used in offline tests)
        cmd = [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=#111827:s=1080x1920:r=30:d={dur:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            str(clip_out),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return clip_out

    def assemble_production(
        self,
        production: Production,
        storyboard_id,
        audio_asset: MediaAsset,
        captions_asset: MediaAsset | None = None,
    ) -> tuple[MediaAsset, MediaAsset]:
        """Render final 9:16 1080x1920 30FPS H.264/AAC MP4 and thumbnail image."""
        if shutil.which(self.settings.ffmpeg_bin) is None:
            raise RuntimeError("FFmpeg binary is not installed or not on PATH; cannot assemble video.")

        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="VIDEO_EDITING",
            provider="ffmpeg",
            model="libx264+aac",
            status="running",
            input_summary={"storyboard_id": str(storyboard_id)},
        )
        self.db.add(run)
        self.db.commit()

        try:
            scenes = list(
                self.db.scalars(
                    select(ProductionScene)
                    .where(ProductionScene.storyboard_id == storyboard_id)
                    .order_by(ProductionScene.scene_number.asc())
                )
            )
            if not scenes:
                raise RuntimeError("No storyboard scenes found for video assembly.")

            with tempfile.TemporaryDirectory(prefix=f"ytbat_{production.id}_") as tmp:
                work_dir = Path(tmp)
                clips: list[Path] = []
                for sc in scenes:
                    asset = self.db.get(MediaAsset, sc.selected_asset_id) if sc.selected_asset_id else None
                    clips.append(self._prepare_scene_clip(sc, asset, work_dir))

                concat_list = work_dir / "concat.txt"
                concat_list.write_text(
                    "\n".join(f"file '{c.as_posix()}'" for c in clips),
                    encoding="utf-8",
                )
                video_only = work_dir / "stitched.mp4"
                subprocess.run(
                    [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-f",
                        "concat",
                        "-safe",
                        "0",
                        "-i",
                        str(concat_list),
                        "-c",
                        "copy",
                        str(video_only),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )

                audio_path = Path(self.storage.get_local_path(audio_asset.storage_key))
                final_mp4 = work_dir / "final_short.mp4"

                vf_filters = ["eq=contrast=1.04:saturation=1.05"]
                if captions_asset is not None:
                    srt_src = Path(self.storage.get_local_path(captions_asset.storage_key))
                    if srt_src.exists():
                        srt_local = work_dir / "captions.srt"
                        srt_local.write_bytes(srt_src.read_bytes())
                        escaped = srt_local.as_posix().replace(":", "\\:")
                        vf_filters.append(
                            f"subtitles='{escaped}':force_style='FontName=Arial,FontSize=16,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Alignment=2,MarginV=65'"
                        )

                subprocess.run(
                    [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-i",
                        str(video_only),
                        "-i",
                        str(audio_path),
                        "-vf",
                        ",".join(vf_filters),
                        "-r",
                        "30",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "medium",
                        "-crf",
                        "20",
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-ar",
                        "48000",
                        "-movflags",
                        "+faststart",
                        "-shortest",
                        str(final_mp4),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )

                probe = self.probe_media(final_mp4)
                v_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
                a_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), {})
                duration_val = float(probe.get("format", {}).get("duration", 0.0))

                # Extract representative cover thumbnail frame
                thumb_path = work_dir / "thumbnail.png"
                subprocess.run(
                    [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-ss",
                        f"{min(1.0, max(0.0, duration_val / 3.0)):.2f}",
                        "-i",
                        str(final_mp4),
                        "-vframes",
                        "1",
                        str(thumb_path),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )

                rights = AssetRights(
                    owner_user_id=production.owner_user_id,
                    source_type="channel_owned",
                    licensor_name="channel_production",
                    license_name="Assembled final YouTube Short master",
                    commercial_use_allowed=True,
                    verified_by_owner=True,
                )
                self.db.add(rights)
                self.db.flush()

                final_bytes = final_mp4.read_bytes()
                final_key = f"productions/{production.id}/final/short_1080x1920.mp4"
                self.storage.save_bytes(final_key, final_bytes, content_type="video/mp4")

                final_asset = MediaAsset(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    rights_id=rights.id,
                    asset_type="final_video",
                    storage_backend=self.storage.backend_name,
                    storage_key=final_key,
                    mime_type="video/mp4",
                    file_size_bytes=len(final_bytes),
                    duration_sec=Decimal(str(round(duration_val, 3))),
                    width=int(v_stream.get("width", 1080)),
                    height=int(v_stream.get("height", 1920)),
                    fps=Decimal("30.00"),
                    codec_video=v_stream.get("codec_name", "h264"),
                    codec_audio=a_stream.get("codec_name", "aac"),
                    sha256=hashlib.sha256(final_bytes).hexdigest(),
                    provider="ffmpeg",
                    model="h264_aac_30fps",
                    is_intermediate=False,
                    ffprobe_metadata=probe,
                )
                self.db.add(final_asset)
                self.db.flush()

                thumb_bytes = thumb_path.read_bytes()
                thumb_key = f"productions/{production.id}/final/thumbnail.png"
                self.storage.save_bytes(thumb_key, thumb_bytes, content_type="image/png")

                thumb_asset = MediaAsset(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    rights_id=rights.id,
                    asset_type="thumbnail",
                    storage_backend=self.storage.backend_name,
                    storage_key=thumb_key,
                    mime_type="image/png",
                    file_size_bytes=len(thumb_bytes),
                    width=1080,
                    height=1920,
                    sha256=hashlib.sha256(thumb_bytes).hexdigest(),
                    provider="ffmpeg",
                    model="frame_extract",
                    is_intermediate=False,
                )
                self.db.add(thumb_asset)
                self.db.flush()

                production.final_video_asset_id = final_asset.id
                production.thumbnail_asset_id = thumb_asset.id
                production.actual_duration_sec = Decimal(str(round(duration_val, 2)))

                run.status = "completed"
                run.completed_at = datetime.now(timezone.utc)
                run.output_summary = {
                    "final_video_asset_id": str(final_asset.id),
                    "thumbnail_asset_id": str(thumb_asset.id),
                    "duration_sec": duration_val,
                    "resolution": f"{final_asset.width}x{final_asset.height}",
                }
                self.db.commit()
                self.db.refresh(final_asset)
                self.db.refresh(thumb_asset)
                return final_asset, thumb_asset
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(timezone.utc)
            run.error_message = str(exc)
            self.db.commit()
            raise
