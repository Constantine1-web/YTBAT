"""FFmpeg Editing Worker: audio-synced pacing, Ken Burns motion, xfade transitions, ASS captions, & 4 thumbnails."""

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import textwrap
import threading
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.formats import FormatProfile, get_format_profile, resolve_production_format
from app.db.models import (
    AgentRun,
    AssetRights,
    ChannelProfile,
    MediaAsset,
    Production,
    ProductionScene,
)
from app.providers.storage_r2 import get_storage_provider
from app.workers.niche_blueprint import get_channel_niche_blueprint
from app.workers.render_control import (
    RenderFenceLostError,
    RenderSlotLeaseManager,
    check_disk_space_budget,
    compute_scene_input_hash,
    lookup_reusable_checkpoint,
    upsert_checkpoint,
)

XFADE_DURATION_SEC = 0.30
MOTION_PRESET_CYCLE = ("zoom_in", "pan_right", "zoom_out", "pan_left", "tilt_up")
BOLD_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def compute_synced_scene_durations(
    planned_durations: list[float],
    audio_duration_sec: float,
    xfade_duration_sec: float = XFADE_DURATION_SEC,
    tail_pad_sec: float = 0.40,
) -> list[float]:
    """Scale scene durations proportionally so stitched video matches narration + tail pad without clipping."""
    n = len(planned_durations)
    if n == 0:
        return []
    safe_planned = [max(1.5, float(d)) for d in planned_durations]
    if audio_duration_sec <= 0.2:
        return [round(d, 3) for d in safe_planned]

    min_clip = max(1.2, xfade_duration_sec + 0.65)
    target_video_dur = max(min_clip, float(audio_duration_sec) + tail_pad_sec)

    if n == 1:
        return [round(target_video_dur, 3)]

    overlap_total = (n - 1) * xfade_duration_sec
    target_sum = target_video_dur + overlap_total
    planned_sum = sum(safe_planned) or float(n)
    scale = target_sum / planned_sum

    scaled = [max(min_clip, d * scale) for d in safe_planned]
    # Frame-align to 30fps (1/30s increments) and reconcile rounding onto last scene
    aligned = [round(round(d * 30.0) / 30.0, 3) for d in scaled]
    actual_stitched = sum(aligned) - overlap_total
    drift = target_video_dur - actual_stitched
    if abs(drift) > 0.05:
        adjusted_last = max(min_clip, aligned[-1] + drift)
        aligned[-1] = round(round(adjusted_last * 30.0) / 30.0, 3)
    return aligned


def resolve_motion_preset(camera_direction: str | None, scene_index: int) -> str:
    """Map storyboard camera_direction to a Ken Burns preset, alternating smoothly when unspecified."""
    raw = (camera_direction or "").strip().lower().replace("-", "_")
    if raw in MOTION_PRESET_CYCLE:
        return raw
    if any(k in raw for k in ("pull", "zoom_out", "zoom out", "wide", "back")):
        return "zoom_out"
    if any(k in raw for k in ("pan_left", "pan left", "left")):
        return "pan_left"
    if any(k in raw for k in ("pan_right", "pan right", "right", "pan across", "pan")):
        return "pan_right"
    if any(k in raw for k in ("tilt", "vertical", "rise", "up")):
        return "tilt_up"
    if any(k in raw for k in ("push", "zoom_in", "zoom in", "macro", "close")):
        return "zoom_in"
    return MOTION_PRESET_CYCLE[scene_index % len(MOTION_PRESET_CYCLE)]


def build_ken_burns_filter(
    preset: str,
    frames: int,
    zoom_intensity: float = 0.12,
    width: int = 1080,
    height: int = 1920,
) -> str:
    """Build smooth 30fps zoompan filter using oversampled canvas to avoid edge artifacts."""
    total_frames = max(1, int(frames))
    denom = max(1, total_frames - 1)
    zi = max(0.05, min(0.20, float(zoom_intensity)))
    max_z = round(1.0 + zi, 3)
    ow = max(width + 2, int(round(width * 1.067)) // 2 * 2)
    oh = max(height + 2, int(round(height * 1.067)) // 2 * 2)

    if preset == "zoom_out":
        zp = f"z='max({max_z}-{zi:.3f}*on/{denom},1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    elif preset == "pan_right":
        zp = f"z='{max_z}':x='min(max((iw-iw/zoom)*on/{denom},0),iw-iw/zoom)':y='ih/2-(ih/zoom/2)'"
    elif preset == "pan_left":
        zp = f"z='{max_z}':x='min(max((iw-iw/zoom)*(1-on/{denom}),0),iw-iw/zoom)':y='ih/2-(ih/zoom/2)'"
    elif preset == "tilt_up":
        zp = f"z='{max_z}':x='iw/2-(iw/zoom/2)':y='min(max((ih-ih/zoom)*(1-on/{denom}),0),ih-ih/zoom)'"
    else:
        zp = f"z='min(1.0+{zi:.3f}*on/{denom},{max_z})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"

    return (
        f"scale={ow}:{oh}:force_original_aspect_ratio=increase,crop={ow}:{oh},"
        f"zoompan={zp}:d={total_frames}:s={width}x{height}:fps=30,format=yuv420p"
    )


def map_transition_to_xfade(transition: str | None) -> str:
    """Map storyboard transition tokens onto valid FFmpeg xfade transition names."""
    key = (transition or "").strip().lower().replace("-", "_").replace(" ", "_")
    mapping = {
        "cut": "fade",
        "crossfade": "fade",
        "dissolve": "dissolve",
        "fade": "fade",
        "fade_black": "fadeblack",
        "fadeblack": "fadeblack",
        "fade_out": "fadeblack",
        "slide_left": "slideleft",
        "slideleft": "slideleft",
        "slide_right": "slideright",
        "slideright": "slideright",
        "wipe_left": "wipeleft",
        "wipeleft": "wipeleft",
        "wipe_right": "wiperight",
        "wiperight": "wiperight",
        "smooth_left": "smoothleft",
        "smoothleft": "smoothleft",
    }
    return mapping.get(key, "fade")


def build_xfade_filtergraph(
    clip_durations: list[float],
    transitions: list[str],
    xfade_duration_sec: float = XFADE_DURATION_SEC,
) -> str:
    """Build deterministic timebase-synchronized FFmpeg xfade filter_complex chaining N clips."""
    n = len(clip_durations)
    if n < 2:
        raise ValueError("build_xfade_filtergraph requires at least 2 clips.")

    parts: list[str] = []
    for idx in range(n):
        parts.append(f"[{idx}:v]fps=30,settb=1/30000,format=yuv420p[v{idx}]")

    prev_label = "v0"
    cumulative_dur = max(xfade_duration_sec + 0.1, float(clip_durations[0]))
    for idx in range(1, n):
        tr_name = map_transition_to_xfade(transitions[idx - 1] if idx - 1 < len(transitions) else "fade")
        offset = max(0.05, cumulative_dur - xfade_duration_sec)
        out_label = "vout" if idx == n - 1 else f"xf{idx}"
        parts.append(
            f"[{prev_label}][v{idx}]xfade=transition={tr_name}:duration={xfade_duration_sec:.3f}:offset={offset:.3f}[{out_label}]"
        )
        cumulative_dur = offset + max(xfade_duration_sec + 0.1, float(clip_durations[idx]))
        prev_label = out_label

    return ";".join(parts)


def _escape_drawtext(value: str) -> str:
    return (
        value.replace("'", "\u2019")
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("%", "\\%")
        .replace(",", "\\,")
        .replace(";", "\\;")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def _find_bold_font() -> str | None:
    for candidate in BOLD_FONT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return None


def compute_transition_cut_offsets(clip_durations: list[float], xfade_duration_sec: float) -> list[float]:
    """Return exact cumulative timeline timestamps (in seconds) where xfade transitions occur."""
    if len(clip_durations) < 2:
        return []
    offsets: list[float] = []
    cum = max(xfade_duration_sec + 0.1, float(clip_durations[0]))
    for dur in clip_durations[1:]:
        offset = max(0.05, cum - xfade_duration_sec)
        offsets.append(round(offset, 3))
        cum = offset + max(xfade_duration_sec + 0.1, float(dur))
    return offsets


def pick_safe_thumbnail_timestamps(
    duration_val: float,
    ratios: tuple[tuple[str, float], ...] = (
        ("frame_20pct", 0.20),
        ("frame_50pct", 0.50),
        ("frame_75pct", 0.75),
    ),
    cut_offsets: list[float] | None = None,
    xfade_duration_sec: float = XFADE_DURATION_SEC,
    guard_pad_sec: float = 0.55,
) -> list[tuple[str, float]]:
    """Pick settled candidate cover timestamps strictly outside xfade transition windows."""
    dur = max(0.3, float(duration_val or 0.3))
    lo_bound = min(0.6, dur * 0.1)
    hi_bound = max(lo_bound, dur - 0.35)
    windows = [
        (max(0.0, float(c) - guard_pad_sec), min(dur, float(c) + float(xfade_duration_sec) + guard_pad_sec))
        for c in (cut_offsets or [])
    ]

    def _is_safe(t: float) -> bool:
        return all(not (w0 <= t <= w1) for w0, w1 in windows)

    # Precompute midpoints of each settled scene interval as clean fallbacks
    bounds = [0.0] + [float(c) for c in (cut_offsets or []) if 0.0 < float(c) < dur] + [dur]
    scene_mids = [
        round((bounds[i] + bounds[i + 1]) / 2.0, 2)
        for i in range(len(bounds) - 1)
        if bounds[i + 1] - bounds[i] > 0.2
    ]

    picks: list[tuple[str, float]] = []
    for label, frac in ratios:
        desired = max(lo_bound, min(hi_bound, dur * frac))
        chosen = desired
        if windows and not _is_safe(desired):
            candidates: list[float] = []
            for w0, w1 in windows:
                if w0 - 0.15 >= lo_bound:
                    candidates.append(w0 - 0.15)
                if w1 + 0.15 <= hi_bound:
                    candidates.append(w1 + 0.15)
            candidates.extend(scene_mids)
            safe_cands = [c for c in candidates if lo_bound <= c <= hi_bound and _is_safe(c)]
            if safe_cands:
                chosen = min(safe_cands, key=lambda c: abs(c - desired))
        picks.append((label, round(chosen, 2)))
    return picks


def synthesize_transition_sfx(ffmpeg_bin: str, out_wav: Path) -> bool:
    """Synthesize a crisp, 100% copyright-free 0.38s whoosh/sub-pulse transition SFX via FFmpeg."""
    if shutil.which(ffmpeg_bin) is None:
        return False
    try:
        # Filtered pink-noise air whoosh + soft 58Hz sub pulse at 48kHz stereo
        filter_graph = (
            "[0:a]highpass=f=240,lowpass=f=1800,afade=t=in:st=0:d=0.14,afade=t=out:st=0.18:d=0.20,volume=0.35[n];"
            "[1:a]afade=t=in:st=0:d=0.05,afade=t=out:st=0.10:d=0.28,volume=0.28[sub];"
            "[n][sub]amix=inputs=2:duration=shortest:normalize=0,aformat=sample_rates=48000:channel_layouts=stereo[sfx]"
        )
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anoisesrc=color=pink:sample_rate=48000:duration=0.38",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=58:sample_rate=48000:duration=0.38",
                "-filter_complex",
                filter_graph,
                "-map",
                "[sfx]",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return out_wav.exists() and out_wav.stat().st_size > 1024
    except Exception:
        return False


def build_vox_callout_filter(
    headline: str,
    font_file: str,
    y_top: int = 235,
    accent_hex: str = "#FACC15",
    x_left: int = 90,
    box_width: int = 900,
    box_height: int = 92,
    font_size: int = 38,
) -> str:
    """Animated left-to-right editorial highlighter wipe behind bold journalistic headline."""
    clean_callout = textwrap.shorten(headline.strip().upper(), width=38 if box_width > 1000 else 30, placeholder="...")
    f_esc = font_file.replace(":", "\\:")
    t_esc = _escape_drawtext(clean_callout)
    box_hex = accent_hex if (accent_hex and accent_hex.startswith("#") and len(accent_hex) == 7) else "#FACC15"
    return (
        f",drawbox=x={x_left}:y={y_top}:w='min({box_width},max(24,{box_width}*min(1,t/0.35)))':h={box_height}:color={box_hex}@0.96:t=fill"
        f",drawbox=x={x_left}:y={y_top}:w=10:h={box_height}:color=#111111@0.95:t=fill"
        f",drawtext=fontfile='{f_esc}':text='{t_esc}':fontcolor=#111111:"
        f"fontsize={font_size}:x=(w-text_w)/2:y={y_top + max(14, (box_height - font_size) // 2)}:alpha='min(1,max(0,(t-0.08)/0.20))'"
    )


def build_vox_paper_cutout_command(
    ffmpeg_bin: str,
    src_path: Path,
    clip_out: Path,
    dur: float,
    frames: int,
    preset: str,
    zoom_intensity: float,
    headline: str = "",
    font_file: str | None = None,
    warm_paper: bool = True,
    width: int = 1080,
    height: int = 1920,
) -> list[str]:
    """Build authentic Vox-style editorial graph-paper canvas with animated framed archival cutout."""
    bg_hex = "#EFECE4" if warm_paper else "#14161B"
    grid_color = "black@0.055" if warm_paper else "white@0.055"
    shadow_color = "black@0.22" if warm_paper else "black@0.48"
    border_color = "#18181B@0.88" if warm_paper else "#FACC15@0.75"
    label_bg = "#FACC15@0.96"

    zi = max(0.05, min(0.18, float(zoom_intensity)))
    max_z = round(1.0 + zi, 3)
    denom = max(1, int(frames) - 1)
    if preset == "zoom_out":
        zp = f"z='max({max_z}-{zi:.3f}*on/{denom},1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    elif preset == "pan_right":
        zp = f"z='{max_z}':x='min(max((iw-iw/zoom)*on/{denom},0),iw-iw/zoom)':y='ih/2-(ih/zoom/2)'"
    elif preset == "pan_left":
        zp = f"z='{max_z}':x='min(max((iw-iw/zoom)*(1-on/{denom}),0),iw-iw/zoom)':y='ih/2-(ih/zoom/2)'"
    else:
        zp = f"z='min(1.0+{zi:.3f}*on/{denom},{max_z})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"

    if width > height:
        cut_x, cut_y, cut_w, cut_h = 180, 172, 1560, 740
        src_w, src_h = 1720, 820
        hl_x, hl_y, hl_w, hl_h, hl_fs = 260, 64, 1400, 82, 36
    else:
        cut_x, cut_y, cut_w, cut_h = 80, 420, 920, 980
        src_w, src_h = 1040, 1100
        hl_x, hl_y, hl_w, hl_h, hl_fs = 90, 245, 900, 92, 38

    fg_parts = [
        f"[0:v]drawgrid=w=64:h=64:t=1:c={grid_color}"
        f",drawbox=x={cut_x + 14}:y={cut_y + 14}:w={cut_w}:h={cut_h}:color={shadow_color}:t=fill"
        f",drawbox=x={cut_x - 6}:y={cut_y - 6}:w={cut_w + 12}:h={cut_h + 12}:color={border_color}:t=fill"
        f",drawbox=x={cut_x}:y={cut_y}:w={cut_w}:h=10:color={label_bg}:t=fill[bg]",
        f"[1:v]scale={src_w}:{src_h}:force_original_aspect_ratio=increase,crop={src_w}:{src_h},"
        f"zoompan={zp}:d={max(1, frames)}:s={cut_w}x{cut_h}:fps=30,format=yuv420p[cut]",
        f"[bg][cut]overlay=x={cut_x}:y={cut_y}:shortest=1[comp]",
    ]
    post_filter = "[comp]format=yuv420p"
    if headline and headline.strip() and font_file:
        post_filter += build_vox_callout_filter(
            headline, font_file, y_top=hl_y, x_left=hl_x, box_width=hl_w, box_height=hl_h, font_size=hl_fs
        )
    post_filter += "[vout]"
    fg_parts.append(post_filter)

    return [
        ffmpeg_bin,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={bg_hex}:s={width}x{height}:r=30:d={dur:.3f}",
        "-i",
        str(src_path),
        "-filter_complex",
        ";".join(fg_parts),
        "-map",
        "[vout]",
        "-t",
        f"{dur:.3f}",
        "-r",
        "30",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(clip_out),
    ]


def resolve_scene_sfx_cue(
    next_scene: ProductionScene,
    cut_index: int,
    sfx_palette: str | None = None,
) -> str:
    """Choose a subtle copyright-free SFX cue matching visual treatment, callout context, and niche palette."""
    vtype = (next_scene.visual_type or "").lower()
    tr = (next_scene.transition or "").lower()
    prompt_desc = f"{next_scene.generation_prompt or ''} {next_scene.visual_description or ''}".lower()
    if sfx_palette == "vox_editorial":
        if (next_scene.on_screen_text or "").strip():
            return "chime" if cut_index % 2 == 0 else "shutter"
        return "shutter" if cut_index % 2 == 0 else "whoosh"
    if sfx_palette == "voxel_pop" or "voxel" in prompt_desc:
        if (next_scene.on_screen_text or "").strip():
            return "chime"
        return "voxel_pop" if cut_index % 2 == 0 else "whoosh"
    if sfx_palette == "cinematic_riser":
        if cut_index == 0 or tr in {"fade_black", "fade"}:
            return "riser"
        return "shutter" if cut_index % 2 == 1 else "whoosh"
    if sfx_palette == "subtle_click":
        return "chime" if (next_scene.on_screen_text or "").strip() else "shutter"
    if sfx_palette == "sharp_whoosh":
        return "chime" if vtype in {"data_viz", "motion_graphic", "animated_map"} else "whoosh"
    if cut_index == 0 and tr in {"fade", "crossfade", "fade_black"}:
        return "riser"
    if (next_scene.on_screen_text or "").strip() or vtype in {"data_viz", "motion_graphic", "animated_map"}:
        return "chime"
    if vtype == "historical_illustration" or "archival" in (next_scene.visual_description or "").lower():
        return "shutter"
    return "whoosh"


def synthesize_scene_sfx(ffmpeg_bin: str, cue_type: str, out_wav: Path) -> bool:
    """Synthesize a clean copyright-free contextual SFX WAV ('whoosh', 'chime', 'shutter', 'riser', or 'voxel_pop')."""
    if shutil.which(ffmpeg_bin) is None:
        return False
    if cue_type == "whoosh":
        return synthesize_transition_sfx(ffmpeg_bin, out_wav)
    try:
        if cue_type == "voxel_pop":
            fg = (
                "[0:a]afade=t=in:st=0:d=0.008,afade=t=out:st=0.025:d=0.11,volume=0.22[b1];"
                "[1:a]afade=t=in:st=0:d=0.008,afade=t=out:st=0.020:d=0.09,volume=0.14[b2];"
                "[b1][b2]amix=inputs=2:duration=shortest:normalize=0,aformat=sample_rates=48000:channel_layouts=stereo[sfx]"
            )
            cmd = [
                ffmpeg_bin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:sample_rate=48000:duration=0.14",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=660:sample_rate=48000:duration=0.14",
                "-filter_complex",
                fg,
                "-map",
                "[sfx]",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ]
        elif cue_type == "shutter":
            cmd = [
                ffmpeg_bin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anoisesrc=color=white:sample_rate=48000:duration=0.14",
                "-af",
                "highpass=f=900,lowpass=f=4200,afade=t=in:st=0:d=0.01,afade=t=out:st=0.04:d=0.10,volume=0.30,aformat=sample_rates=48000:channel_layouts=stereo",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ]
        elif cue_type == "chime":
            fg = (
                "[0:a]afade=t=in:st=0:d=0.015,afade=t=out:st=0.08:d=0.24,volume=0.16[c1];"
                "[1:a]afade=t=in:st=0:d=0.015,afade=t=out:st=0.06:d=0.26,volume=0.10[c2];"
                "[c1][c2]amix=inputs=2:duration=shortest:normalize=0,aformat=sample_rates=48000:channel_layouts=stereo[sfx]"
            )
            cmd = [
                ffmpeg_bin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=880:sample_rate=48000:duration=0.32",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=1320:sample_rate=48000:duration=0.32",
                "-filter_complex",
                fg,
                "-map",
                "[sfx]",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ]
        else:  # riser
            fg = (
                "[0:a]bandpass=f=420:width_type=h:width=320,afade=t=in:st=0:d=0.30,afade=t=out:st=0.32:d=0.10,volume=0.26[rn];"
                "[1:a]afade=t=in:st=0:d=0.18,afade=t=out:st=0.28:d=0.14,volume=0.22[rs];"
                "[rn][rs]amix=inputs=2:duration=shortest:normalize=0,aformat=sample_rates=48000:channel_layouts=stereo[sfx]"
            )
            cmd = [
                ffmpeg_bin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anoisesrc=color=pink:sample_rate=48000:duration=0.42",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=72:sample_rate=48000:duration=0.42",
                "-filter_complex",
                fg,
                "-map",
                "[sfx]",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return out_wav.exists() and out_wav.stat().st_size > 1024
    except Exception:
        return False


class EditingWorker:
    """Assembles scenes, narration, captions, transitions, and 4 cover thumbnails into 1080x1920 30FPS MP4."""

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

    def _safe_probe_duration(self, file_path: Path, fallback: float) -> float:
        if not file_path.exists() or shutil.which(self.settings.ffprobe_bin) is None:
            return fallback
        try:
            probe = self.probe_media(file_path)
            dur = float(probe.get("format", {}).get("duration", 0.0))
            return dur if dur > 0.1 else fallback
        except Exception:
            return fallback

    def _prepare_scene_clip(
        self,
        scene: ProductionScene,
        asset: MediaAsset | None,
        work_dir: Path,
        target_duration_sec: float,
        scene_index: int,
        zoom_intensity: float = 0.12,
        vox_mode: bool = False,
        accent_hex: str = "#FACC15",
        fallback_real_assets: list[tuple[MediaAsset, Path]] | None = None,
        fmt: FormatProfile | None = None,
    ) -> tuple[Path, float]:
        """Normalize each scene asset into a target-format 30fps H.264 clip with Vox/Ken Burns motion & zero blank frames."""
        profile = fmt or get_format_profile("shorts_9x16")
        w, h = profile.width, profile.height
        clip_out = work_dir / f"norm_scene_{scene.scene_number:02d}.mp4"
        frames = max(36, int(round(max(1.2, target_duration_sec) * 30)))
        dur = frames / 30.0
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

        # Zero-blank-scene rescue: reuse a valid sibling real asset with alternate framing if this scene is missing/invalid
        if (not is_image and not is_valid_video) or src_path is None or not src_path.exists():
            if fallback_real_assets:
                fb_asset, fb_path = fallback_real_assets[scene_index % len(fallback_real_assets)]
                asset = fb_asset
                src_path = fb_path
                is_image = fb_asset.asset_type == "scene_image"
                is_valid_video = fb_asset.asset_type in {"scene_video", "stock_video"}

        vf_vertical = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30,format=yuv420p"

        # Callout badge: animated Vox yellow highlighter in Vox mode, else documentary callout bar
        callout_filter = ""
        font_file = _find_bold_font()
        is_fallback_card = asset is not None and asset.provider == "ffmpeg_editorial"
        if not is_fallback_card and scene.on_screen_text and scene.on_screen_text.strip() and font_file:
            if vox_mode:
                callout_filter = build_vox_callout_filter(
                    scene.on_screen_text,
                    font_file,
                    y_top=profile.callout_y,
                    accent_hex=accent_hex,
                    x_left=profile.callout_x,
                    box_width=profile.callout_width,
                    box_height=profile.callout_height,
                    font_size=profile.callout_font_size,
                )
            else:
                clean_callout = textwrap.shorten(scene.on_screen_text.strip().upper(), width=34, placeholder="...")
                f_esc = font_file.replace(":", "\\:")
                t_esc = _escape_drawtext(clean_callout)
                box_hex = accent_hex if (accent_hex and accent_hex.startswith("#") and len(accent_hex) == 7) else "#ef4444"
                callout_filter = (
                    f",drawbox=x={profile.callout_x}:y={profile.callout_y}:w={profile.callout_width}:h={profile.callout_height}:color=black@0.58:t=fill"
                    f",drawbox=x={profile.callout_x}:y={profile.callout_y}:w=8:h={profile.callout_height}:color={box_hex}@0.92:t=fill"
                    f",drawtext=fontfile='{f_esc}':text='{t_esc}':fontcolor=white:"
                    f"fontsize={profile.callout_font_size}:borderw=2:bordercolor=black:x=(w-text_w)/2:y={profile.callout_y + max(12, (profile.callout_height - profile.callout_font_size) // 2)}"
                )

        if is_image and src_path and src_path.exists():
            preset = resolve_motion_preset(scene.camera_direction, scene_index)
            is_full_canvas_vox_svg = asset is not None and asset.provider in {"gemini_vox_svg", "procedural_vox_svg"}
            if is_full_canvas_vox_svg:
                svg_zoom = min(float(zoom_intensity), 0.08)
                vf_kb = build_ken_burns_filter(preset, frames, zoom_intensity=svg_zoom, width=w, height=h) + callout_filter
                cmd = [
                    ffmpeg,
                    "-y",
                    "-i",
                    str(src_path),
                    "-vf",
                    vf_kb,
                    "-t",
                    f"{dur:.3f}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-pix_fmt",
                    "yuv420p",
                    "-an",
                    str(clip_out),
                ]
                subprocess.run(cmd, check=True, capture_output=True, text=True)
                actual_dur = self._safe_probe_duration(clip_out, dur)
                return clip_out, actual_dur

            if vox_mode and not is_fallback_card and scene_index % 2 == 0:
                cmd = build_vox_paper_cutout_command(
                    ffmpeg_bin=ffmpeg,
                    src_path=src_path,
                    clip_out=clip_out,
                    dur=dur,
                    frames=frames,
                    preset=preset,
                    zoom_intensity=zoom_intensity,
                    headline=(scene.on_screen_text or "").strip(),
                    font_file=font_file,
                    warm_paper=(scene_index % 4 == 0),
                    width=w,
                    height=h,
                )
                try:
                    subprocess.run(cmd, check=True, capture_output=True, text=True)
                    return clip_out, self._safe_probe_duration(clip_out, dur)
                except Exception:
                    pass

            vf_kb = build_ken_burns_filter(preset, frames, zoom_intensity=zoom_intensity, width=w, height=h) + callout_filter
            cmd = [
                ffmpeg,
                "-y",
                "-i",
                str(src_path),
                "-vf",
                vf_kb,
                "-t",
                f"{dur:.3f}",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(clip_out),
            ]
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            actual_dur = self._safe_probe_duration(clip_out, dur)
            return clip_out, actual_dur

        if is_valid_video:
            # Skip opening 0.8s ONLY on external long stock footage; AI-animated scene_video clips start cleanly at t=0.0s!
            src_vid_dur = self._safe_probe_duration(src_path, dur)
            ss_offset = 0.8 if (asset is not None and asset.asset_type == "stock_video" and src_vid_dur > dur + 2.0) else 0.0
            is_ai_animated = asset is not None and asset.asset_type == "scene_video"
            stream_args = (["-stream_loop", "-1"] if (not is_ai_animated or src_vid_dur + 0.15 < dur) else [])
            cmd = [
                ffmpeg,
                "-y",
                *stream_args,
                *(["-ss", f"{ss_offset:.2f}"] if ss_offset > 0 else []),
                "-i",
                str(src_path),
                "-vf",
                vf_vertical + callout_filter,
                "-t",
                f"{dur:.3f}",
                "-r",
                "30",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(clip_out),
            ]
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            actual_dur = self._safe_probe_duration(clip_out, dur)
            return clip_out, actual_dur

        # Styled editorial graph-paper fallback (only reached if zero real assets exist anywhere on disk)
        palette = ("#161513", "#13171F", "#1A1816", "#14191D", "#191714")
        bg_hex = palette[scene_index % len(palette)]
        cmd = [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={bg_hex}:s={w}x{h}:r=30:d={dur:.3f}",
            "-vf",
            f"drawgrid=w=64:h=64:t=1:c=white@0.05,drawbox=x={profile.callout_x}:y={h // 2}:w='min({profile.callout_width},max(24,{profile.callout_width}*min(1,t/0.45)))':h=16:color=#FACC15@0.9:t=fill",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            str(clip_out),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        actual_dur = self._safe_probe_duration(clip_out, dur)
        return clip_out, actual_dur

    def _stitch_clips(
        self,
        clips: list[Path],
        clip_durations: list[float],
        transitions: list[str],
        work_dir: Path,
        xfade_duration_sec: float = XFADE_DURATION_SEC,
    ) -> Path:
        video_only = work_dir / "stitched.mp4"
        if len(clips) == 1:
            shutil.copy2(clips[0], video_only)
            return video_only

        xfade_dur = min(xfade_duration_sec, min(clip_durations) * 0.35)
        filter_complex = build_xfade_filtergraph(clip_durations, transitions, xfade_duration_sec=xfade_dur)
        cmd = [self.settings.ffmpeg_bin, "-y"]
        for c in clips:
            cmd.extend(["-i", str(c)])
        cmd.extend(
            [
                "-filter_complex",
                filter_complex,
                "-map",
                "[vout]",
                "-r",
                "30",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(video_only),
            ]
        )
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return video_only

    def _extract_candidate_thumbnails(
        self,
        final_mp4: Path,
        duration_val: float,
        production: Production,
        work_dir: Path,
        cut_offsets: list[float] | None = None,
        xfade_duration_sec: float = XFADE_DURATION_SEC,
    ) -> list[tuple[str, Path]]:
        """Extract 3 settled candidate frames (avoiding xfade transition windows) plus 1 bold cover variant."""
        ffmpeg = self.settings.ffmpeg_bin
        candidates: list[tuple[str, Path]] = []
        picks = pick_safe_thumbnail_timestamps(
            duration_val,
            cut_offsets=cut_offsets,
            xfade_duration_sec=xfade_duration_sec,
        )

        for label, ts in picks:
            out_png = work_dir / f"thumb_{label}.png"
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-ss",
                    f"{ts:.2f}",
                    "-i",
                    str(final_mp4),
                    "-vframes",
                    "1",
                    str(out_png),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            if out_png.exists():
                candidates.append((label, out_png))

        # Build 4th bold cover variant using the 20% frame with dramatic contrast + bold title banner
        base_frame = candidates[0][1] if candidates else None
        if base_frame is not None:
            cover_png = work_dir / "thumb_bold_cover.png"
            raw_title = (production.proposed_youtube_title or production.title or "SHORT").strip().upper()
            wrapped_lines = textwrap.wrap(raw_title[:68], width=18)[:3]
            font_file = _find_bold_font()
            cover_created = False

            if font_file and wrapped_lines:
                is_wide = getattr(production, "output_format", "shorts_9x16") == "longform_16x9"
                band_y = 320 if is_wide else 680
                band_h = 420 if is_wide else 520
                line_height = 88 if is_wide else 104
                cover_fs = 68 if is_wide else 78
                center_y = 530 if is_wide else 940
                filters = [
                    "eq=contrast=1.12:saturation=1.18:brightness=-0.04",
                    f"drawbox=x=0:y={band_y}:w=iw:h={band_h}:color=black@0.58:t=fill",
                ]
                font_esc = font_file.replace(":", "\\:")
                start_y = center_y - int((len(wrapped_lines) * line_height) / 2)
                for idx, line in enumerate(wrapped_lines):
                    txt_esc = _escape_drawtext(line)
                    y_pos = start_y + idx * line_height
                    filters.append(
                        f"drawtext=fontfile='{font_esc}':text='{txt_esc}':fontcolor=white:"
                        f"fontsize={cover_fs}:borderw=6:bordercolor=black:x=(w-text_w)/2:y={y_pos}"
                    )
                try:
                    subprocess.run(
                        [
                            ffmpeg,
                            "-y",
                            "-i",
                            str(base_frame),
                            "-vf",
                            ",".join(filters),
                            "-vframes",
                            "1",
                            str(cover_png),
                        ],
                        check=True,
                        capture_output=True,
                        text=True,
                    )
                    cover_created = cover_png.exists()
                except Exception:
                    cover_created = False

            if not cover_created:
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-i",
                        str(base_frame),
                        "-vf",
                        "eq=contrast=1.14:saturation=1.20,vignette=PI/5",
                        "-vframes",
                        "1",
                        str(cover_png),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            if cover_png.exists():
                candidates.insert(0, ("bold_cover_variant", cover_png))

        return candidates

    def assemble_production(
        self,
        production: Production,
        storyboard_id,
        audio_asset: MediaAsset,
        captions_asset: MediaAsset | None = None,
    ) -> tuple[MediaAsset, MediaAsset]:
        """Render final 9:16 1080x1920 30FPS H.264/AAC MP4 and 4 selectable cover thumbnails."""
        if shutil.which(self.settings.ffmpeg_bin) is None:
            raise RuntimeError("FFmpeg binary is not installed or not on PATH; cannot assemble video.")

        import os
        import time

        run_t0 = time.monotonic()
        worker_id = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        lease_handle = RenderSlotLeaseManager.acquire(
            self.db,
            host_key=self.settings.render_host_key,
            worker_id=worker_id,
            production_id=production.id,
            max_concurrency=self.settings.max_render_concurrency,
            lease_seconds=self.settings.render_lease_seconds,
        )

        hb_stop = threading.Event()

        def _lease_heartbeat() -> None:
            # Open separate short-lived session ONLY on PostgreSQL (SQLite tests stay single-threaded)
            if self.db.bind is None or self.db.bind.dialect.name != "postgresql":
                return
            from app.db.session import get_session_factory

            interval = max(10.0, self.settings.render_lease_seconds / 3.0)
            while not hb_stop.wait(interval):
                try:
                    with get_session_factory()() as hb_db:
                        if not RenderSlotLeaseManager.heartbeat(
                            hb_db, lease_handle, lease_seconds=self.settings.render_lease_seconds
                        ):
                            break
                except Exception:
                    break

        hb_thread = threading.Thread(target=_lease_heartbeat, daemon=True)
        hb_thread.start()

        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="VIDEO_EDITING",
            provider="ffmpeg",
            model="libx264+aac+xfade+ass",
            status="running",
            input_summary={
                "storyboard_id": str(storyboard_id),
                "output_format": getattr(production, "output_format", "shorts_9x16"),
                "render_mode": "full_render",
                "audio_duration_sec": float(audio_asset.duration_sec or 0),
                "fencing_token": lease_handle.fencing_token,
                "slot_index": lease_handle.slot_index,
                "host_profile": {"cpu_count": os.cpu_count() or 1},
            },
        )
        self.db.add(run)
        # Commit BEFORE long FFmpeg work so zero open DB transactions remain held
        self.db.commit()

        staging_dir: Path | None = None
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

            fmt = resolve_production_format(production)
            channel = self.db.get(ChannelProfile, production.channel_id) if production.channel_id else None
            blueprint = get_channel_niche_blueprint(channel)
            niche_pacing = blueprint["pacing_profile"]
            niche_visual = blueprint["visual_style"]
            niche_audio = blueprint["audio_and_sfx"]
            niche_xfade = float(niche_pacing.get("xfade_duration_sec", XFADE_DURATION_SEC))
            niche_zoom = float(niche_pacing.get("zoom_intensity", 0.12))
            niche_sfx_palette = str(niche_audio.get("sfx_palette") or "")
            niche_color_grade = str(niche_visual.get("color_grade_ffmpeg") or "eq=contrast=1.06:saturation=1.07:brightness=-0.015,vignette=PI/6")
            niche_progress_hex = str(niche_visual.get("progress_bar_hex") or "#F5F5F7")
            niche_is_vox = bool(niche_visual.get("is_vox"))

            # Dynamic disk-space budget guard (output + intermediates + temp + configured floor)
            est_dur_for_disk = max(15.0, float(audio_asset.duration_sec or production.target_duration_sec or 55.0))
            est_out_bytes = max(10_000_000, int(est_dur_for_disk * 900_000))
            staging_root = Path(self.storage.get_local_path(f"staging/{production.id}"))
            check_disk_space_budget(
                staging_root,
                expected_output_bytes=est_out_bytes,
                intermediate_bytes=est_out_bytes * 2,
                temp_bytes=max(20_000_000, est_out_bytes),
                min_free_bytes=self.settings.min_free_disk_bytes,
            )

            # Pre-collect valid real scene assets so no scene ever renders blank or text-only
            fallback_real_assets: list[tuple[MediaAsset, Path]] = []
            for sc in scenes:
                sc_asset = self.db.get(MediaAsset, sc.selected_asset_id) if sc.selected_asset_id else None
                if sc_asset is None or sc_asset.provider == "ffmpeg_editorial":
                    continue
                sc_path = Path(self.storage.get_local_path(sc_asset.storage_key))
                if not sc_path.exists() or sc_path.stat().st_size < 256:
                    continue
                if sc_asset.asset_type in {"scene_video", "stock_video"} and sc_path.read_bytes()[:16].startswith(b"MOCK_MP4"):
                    continue
                fallback_real_assets.append((sc_asset, sc_path))

            audio_path = Path(self.storage.get_local_path(audio_asset.storage_key))
            actual_audio_dur = self._safe_probe_duration(
                audio_path,
                fallback=float(audio_asset.duration_sec or 0.0),
            )
            synced_durations = compute_synced_scene_durations(
                planned_durations=[float(sc.duration_sec) for sc in scenes],
                audio_duration_sec=actual_audio_dur,
                xfade_duration_sec=niche_xfade,
            )

            # Attempt-specific staging directory prevents stale workers from overwriting each other
            staging_dir = staging_root / f"attempt_{lease_handle.fencing_token}_{uuid.uuid4().hex[:8]}"
            staging_dir.mkdir(parents=True, exist_ok=True)
            work_dir = staging_dir

            # Release read transaction before running FFmpeg scene normalization
            scene_inputs: list[tuple[ProductionScene, MediaAsset | None, str, MediaAsset | None]] = []
            for idx, (sc, target_dur) in enumerate(zip(scenes, synced_durations)):
                asset = self.db.get(MediaAsset, sc.selected_asset_id) if sc.selected_asset_id else None
                in_hash = compute_scene_input_hash(
                    asset_sha256=(asset.sha256 if asset else None),
                    asset_type=(asset.asset_type if asset else "missing"),
                    target_duration_sec=target_dur,
                    camera_direction=sc.camera_direction,
                    transition=sc.transition,
                    on_screen_text=sc.on_screen_text,
                    zoom_intensity=niche_zoom,
                    vox_mode=niche_is_vox,
                    accent_hex=niche_progress_hex,
                    width=fmt.width,
                    height=fmt.height,
                    fps=fmt.fps,
                    format_profile_version=fmt.profile_version,
                )
                cached = lookup_reusable_checkpoint(
                    self.db,
                    production_id=production.id,
                    stage="scene_norm",
                    input_hash=in_hash,
                    storage=self.storage,
                )
                scene_inputs.append((sc, asset, in_hash, cached))
            self.db.commit()

            if True:
                clips: list[Path] = []
                actual_clip_durations: list[float] = []
                transitions: list[str] = []
                cache_hits = 0
                newly_normalized: list[tuple[ProductionScene, str, Path, float]] = []

                for idx, ((sc, asset, in_hash, cached), target_dur) in enumerate(zip(scene_inputs, synced_durations)):
                    if cached is not None:
                        cached_path = Path(self.storage.get_local_path(cached.storage_key))
                        local_clip = work_dir / f"cached_scene_{idx:02d}.mp4"
                        shutil.copy2(cached_path, local_clip)
                        clip_dur = float(cached.duration_sec or target_dur)
                        clips.append(local_clip)
                        actual_clip_durations.append(clip_dur)
                        transitions.append(sc.transition)
                        cache_hits += 1
                        continue
                    clip_path, clip_dur = self._prepare_scene_clip(
                        sc,
                        asset,
                        work_dir,
                        target_duration_sec=target_dur,
                        scene_index=idx,
                        zoom_intensity=niche_zoom,
                        vox_mode=niche_is_vox,
                        accent_hex=niche_progress_hex,
                        fallback_real_assets=fallback_real_assets,
                        fmt=fmt,
                    )
                    clips.append(clip_path)
                    actual_clip_durations.append(clip_dur)
                    transitions.append(sc.transition)
                    newly_normalized.append((sc, in_hash, clip_path, clip_dur))

                video_only = self._stitch_clips(
                    clips, actual_clip_durations, transitions, work_dir, xfade_duration_sec=niche_xfade
                )
                stitched_dur = self._safe_probe_duration(video_only, fallback=actual_audio_dur or 30.0)
                final_mp4 = work_dir / "final_short.mp4"

                # Stage A: Render clean pre-caption graded + audio-mixed master (cached for <20s caption-only re-burns!)
                clean_vf_filters = [
                    niche_color_grade,
                    f"drawbox=x=0:y=0:w='iw*min(1,t/{max(1.0, stitched_dur):.3f})':h=6:color={niche_progress_hex}@0.92:t=fill",
                ]
                caption_vf_filter: str | None = None
                if captions_asset is not None:
                    cap_src = Path(self.storage.get_local_path(captions_asset.storage_key))
                    if cap_src.exists():
                        is_ass = captions_asset.asset_type == "captions_ass" or cap_src.suffix.lower() == ".ass"
                        if is_ass:
                            ass_local = work_dir / "captions.ass"
                            ass_local.write_bytes(cap_src.read_bytes())
                            escaped = ass_local.as_posix().replace(":", "\\:")
                            caption_vf_filter = f"ass='{escaped}'"
                        else:
                            srt_local = work_dir / "captions.srt"
                            srt_local.write_bytes(cap_src.read_bytes())
                            escaped = srt_local.as_posix().replace(":", "\\:")
                            caption_vf_filter = (
                                f"subtitles='{escaped}':force_style='FontName=Liberation Sans,FontSize=20,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=3,Alignment=2,MarginV=120'"
                            )

                # Mix subtle copyright-free scene-matched FFmpeg transition SFX at each cut timestamp when available
                xfade_dur = min(niche_xfade, min(actual_clip_durations) * 0.35) if actual_clip_durations else niche_xfade
                cut_offsets = compute_transition_cut_offsets(actual_clip_durations, xfade_dur)
                cue_files: dict[str, tuple[int, Path]] = {}
                cue_schedule: list[tuple[float, int]] = []
                next_input_idx = 2

                clean_master_mp4 = work_dir / "clean_master.mp4"
                cmd_clean = [
                    self.settings.ffmpeg_bin,
                    "-y",
                    "-i",
                    str(video_only),
                    "-i",
                    str(audio_path),
                ]
                for c_idx, offset_sec in enumerate(cut_offsets):
                    target_scene = scenes[c_idx + 1] if (c_idx + 1) < len(scenes) else scenes[-1]
                    cue = resolve_scene_sfx_cue(target_scene, c_idx, sfx_palette=niche_sfx_palette or None)
                    if cue not in cue_files:
                        cue_wav = work_dir / f"sfx_{cue}.wav"
                        if synthesize_scene_sfx(self.settings.ffmpeg_bin, cue, cue_wav):
                            cue_files[cue] = (next_input_idx, cue_wav)
                            cmd_clean.extend(["-i", str(cue_wav)])
                            next_input_idx += 1
                    if cue in cue_files:
                        cue_schedule.append((offset_sec, cue_files[cue][0]))

                if cue_schedule:
                    delay_branches: list[str] = []
                    for c_idx, (offset_sec, inp_idx) in enumerate(cue_schedule):
                        ms = max(10, int(round(offset_sec * 1000)))
                        delay_branches.append(f"[{inp_idx}:a]adelay={ms}|{ms},volume=0.38[sfx{c_idx}]")
                    inputs_list = "[1:a]" + "".join(f"[sfx{c_idx}]" for c_idx in range(len(cue_schedule)))
                    audio_fc = (
                        f"[0:v]{','.join(clean_vf_filters)}[vout];"
                        + ";".join(delay_branches)
                        + f";{inputs_list}amix=inputs={1 + len(cue_schedule)}:duration=first:normalize=0,apad=pad_dur=0.6[aout]"
                    )
                    cmd_clean.extend(["-filter_complex", audio_fc, "-map", "[vout]", "-map", "[aout]"])
                else:
                    cmd_clean.extend(["-vf", ",".join(clean_vf_filters), "-af", "apad=pad_dur=0.6"])

                cmd_clean.extend(
                    [
                        "-r",
                        "30",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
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
                        str(clean_master_mp4),
                    ]
                )
                subprocess.run(cmd_clean, check=True, capture_output=True, text=True)

                # Stage B: Fast caption burn onto cached clean master (audio copied losslessly)
                if caption_vf_filter:
                    cmd_burn = [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-i",
                        str(clean_master_mp4),
                        "-vf",
                        caption_vf_filter,
                        "-c:v",
                        "libx264",
                        "-preset",
                        "fast",
                        "-crf",
                        "21",
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "copy",
                        "-movflags",
                        "+faststart",
                        str(final_mp4),
                    ]
                    subprocess.run(cmd_burn, check=True, capture_output=True, text=True)
                else:
                    shutil.copy2(clean_master_mp4, final_mp4)

                probe = self.probe_media(final_mp4)
                v_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
                a_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), {})
                duration_val = float(probe.get("format", {}).get("duration", 0.0))

                # Extract cover thumbnails from pre-caption video_only, strictly avoiding xfade transitions!
                thumb_source = video_only if video_only.exists() else final_mp4
                candidate_thumbs = self._extract_candidate_thumbnails(
                    thumb_source,
                    duration_val,
                    production,
                    work_dir,
                    cut_offsets=cut_offsets,
                    xfade_duration_sec=xfade_dur,
                )

                # Mandatory fencing check BEFORE promoting ANY staged artifact or overwriting production pointers
                if not RenderSlotLeaseManager.verify_fence(self.db, lease_handle):
                    raise RenderFenceLostError(
                        f"Lost render slot lease (slot={lease_handle.slot_index}, fence={lease_handle.fencing_token}); aborting promotion."
                    )

                rights = AssetRights(
                    owner_user_id=production.owner_user_id,
                    source_type="channel_owned",
                    licensor_name="channel_production",
                    license_name="Assembled final YouTube master",
                    commercial_use_allowed=True,
                    verified_by_owner=True,
                )
                self.db.add(rights)
                self.db.flush()

                # Persist newly normalized scene clips into scene_normalized_clip DAG checkpoints
                for sc, in_hash, norm_path, norm_dur in newly_normalized:
                    if not norm_path.exists():
                        continue
                    norm_bytes = norm_path.read_bytes()
                    norm_key = f"productions/{production.id}/intermediate/scene_norm_{in_hash[:16]}.mp4"
                    self.storage.save_bytes(norm_key, norm_bytes, content_type="video/mp4")
                    norm_asset = MediaAsset(
                        owner_user_id=production.owner_user_id,
                        production_id=production.id,
                        scene_id=sc.id,
                        rights_id=rights.id,
                        asset_type="scene_normalized_clip",
                        storage_backend=self.storage.backend_name,
                        storage_key=norm_key,
                        mime_type="video/mp4",
                        file_size_bytes=len(norm_bytes),
                        duration_sec=Decimal(str(round(norm_dur, 3))),
                        width=fmt.width,
                        height=fmt.height,
                        fps=Decimal(str(fmt.fps)),
                        codec_video="h264",
                        sha256=hashlib.sha256(norm_bytes).hexdigest(),
                        provider="ffmpeg",
                        model="scene_norm_v1",
                        is_intermediate=True,
                    )
                    self.db.add(norm_asset)
                    self.db.flush()
                    upsert_checkpoint(
                        self.db,
                        owner_user_id=production.owner_user_id,
                        production_id=production.id,
                        scene_id=sc.id,
                        stage="scene_norm",
                        input_hash=in_hash,
                        asset_id=norm_asset.id,
                        format_profile_version=fmt.profile_version,
                        fencing_token=lease_handle.fencing_token,
                        metadata={"scene_number": sc.scene_number},
                    )

                # Mark previous unpinned clean_master rows as superseded (7-day grace period per Decision B)
                now_sup = datetime.now(timezone.utc)
                for prev_cm in self.db.scalars(
                    select(MediaAsset).where(
                        MediaAsset.production_id == production.id,
                        MediaAsset.asset_type == "clean_master",
                        MediaAsset.pinned.is_(False),
                        MediaAsset.superseded_at.is_(None),
                    )
                ):
                    prev_cm.superseded_at = now_sup

                # Persist clean pre-caption master for <20s caption-only re-burns
                clean_bytes = clean_master_mp4.read_bytes()
                clean_key = f"productions/{production.id}/intermediate/clean_master_{fmt.width}x{fmt.height}_{lease_handle.fencing_token}.mp4"
                self.storage.save_bytes(clean_key, clean_bytes, content_type="video/mp4")
                clean_asset = MediaAsset(
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    rights_id=rights.id,
                    asset_type="clean_master",
                    storage_backend=self.storage.backend_name,
                    storage_key=clean_key,
                    mime_type="video/mp4",
                    file_size_bytes=len(clean_bytes),
                    duration_sec=Decimal(str(round(duration_val, 3))),
                    width=int(v_stream.get("width", fmt.width)),
                    height=int(v_stream.get("height", fmt.height)),
                    fps=Decimal("30.00"),
                    codec_video=v_stream.get("codec_name", "h264"),
                    codec_audio=a_stream.get("codec_name", "aac"),
                    sha256=hashlib.sha256(clean_bytes).hexdigest(),
                    provider="ffmpeg",
                    model="clean_pre_caption_master",
                    is_intermediate=True,
                )
                self.db.add(clean_asset)
                self.db.flush()
                upsert_checkpoint(
                    self.db,
                    owner_user_id=production.owner_user_id,
                    production_id=production.id,
                    scene_id=None,
                    stage="clean_master",
                    input_hash=hashlib.sha256(f"{clean_asset.sha256}:{fmt.profile_version}".encode("utf-8")).hexdigest(),
                    asset_id=clean_asset.id,
                    format_profile_version=fmt.profile_version,
                    fencing_token=lease_handle.fencing_token,
                )

                final_bytes = final_mp4.read_bytes()
                final_key = f"productions/{production.id}/final/video_{fmt.width}x{fmt.height}.mp4"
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
                    width=int(v_stream.get("width", fmt.width)),
                    height=int(v_stream.get("height", fmt.height)),
                    fps=Decimal("30.00"),
                    codec_video=v_stream.get("codec_name", "h264"),
                    codec_audio=a_stream.get("codec_name", "aac"),
                    sha256=hashlib.sha256(final_bytes).hexdigest(),
                    provider="ffmpeg",
                    model="h264_aac_30fps_xfade",
                    is_intermediate=False,
                    ffprobe_metadata=probe,
                )
                self.db.add(final_asset)
                self.db.flush()

                thumb_assets: list[MediaAsset] = []
                for label, thumb_file in candidate_thumbs:
                    t_bytes = thumb_file.read_bytes()
                    t_key = f"productions/{production.id}/final/thumbnail_{label}.png"
                    self.storage.save_bytes(t_key, t_bytes, content_type="image/png")
                    t_asset = MediaAsset(
                        owner_user_id=production.owner_user_id,
                        production_id=production.id,
                        rights_id=rights.id,
                        asset_type="thumbnail",
                        storage_backend=self.storage.backend_name,
                        storage_key=t_key,
                        mime_type="image/png",
                        file_size_bytes=len(t_bytes),
                        width=fmt.width,
                        height=fmt.height,
                        sha256=hashlib.sha256(t_bytes).hexdigest(),
                        provider="ffmpeg",
                        model=label,
                        is_intermediate=False,
                    )
                    self.db.add(t_asset)
                    thumb_assets.append(t_asset)
                self.db.flush()

                if not thumb_assets:
                    raise RuntimeError("Failed to extract any cover thumbnail frame from final render.")
                primary_thumb = thumb_assets[0]

                production.final_video_asset_id = final_asset.id
                production.thumbnail_asset_id = primary_thumb.id
                production.actual_duration_sec = Decimal(str(round(duration_val, 2)))
                production.renderer_metadata = {
                    **(production.renderer_metadata if isinstance(production.renderer_metadata, dict) else {}),
                    "last_render_mode": "full_render",
                    "last_rendered_at": datetime.now(timezone.utc).isoformat(),
                    "format_profile_version": fmt.profile_version,
                    "width": int(final_asset.width or fmt.width),
                    "height": int(final_asset.height or fmt.height),
                    "fps": fmt.fps,
                    "duration_sec": round(duration_val, 3),
                    "audio_duration_sec": round(actual_audio_dur, 3),
                    "scene_count": len(scenes),
                    "captions_mode": "ass" if (captions_asset and captions_asset.asset_type == "captions_ass") else ("srt" if captions_asset else "none"),
                    "final_video_asset_id": str(final_asset.id),
                }

                run.status = "completed"
                run.completed_at = datetime.now(timezone.utc)
                run.duration_ms = max(1, int(round((time.monotonic() - run_t0) * 1000)))
                run.input_summary = {
                    **(run.input_summary or {}),
                    "scene_count": len(scenes),
                    "audio_duration_sec": round(actual_audio_dur, 3),
                }
                run.output_summary = {
                    "final_video_asset_id": str(final_asset.id),
                    "thumbnail_asset_id": str(primary_thumb.id),
                    "candidate_thumbnail_count": len(thumb_assets),
                    "scene_cache_hits": cache_hits,
                    "scene_cache_misses": len(newly_normalized),
                    "fencing_token": lease_handle.fencing_token,
                    "duration_sec": duration_val,
                    "audio_duration_sec": round(actual_audio_dur, 3),
                    "resolution": f"{final_asset.width}x{final_asset.height}",
                }
                self.db.commit()
                self.db.refresh(final_asset)
                self.db.refresh(primary_thumb)
                return final_asset, primary_thumb
        except Exception as exc:
            self.db.rollback()
            failed_run = self.db.get(AgentRun, run.id)
            if failed_run is not None:
                failed_run.status = "failed"
                failed_run.completed_at = datetime.now(timezone.utc)
                failed_run.error_message = str(exc)
                self.db.commit()
            raise
        finally:
            hb_stop.set()
            hb_thread.join(timeout=2.0)
            if staging_dir is not None and staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)
            try:
                RenderSlotLeaseManager.release(self.db, lease_handle)
            except Exception:
                pass

    def rebuild_captions_only(
        self,
        production: Production,
        captions_asset: MediaAsset,
    ) -> MediaAsset | None:
        """Fast <20s caption-only re-burn onto cached pre-caption clean_master (lossless audio copy)."""
        if shutil.which(self.settings.ffmpeg_bin) is None:
            return None
        clean_master = self.db.scalar(
            select(MediaAsset)
            .where(
                MediaAsset.production_id == production.id,
                MediaAsset.asset_type == "clean_master",
            )
            .order_by(MediaAsset.created_at.desc())
            .limit(1)
        )
        if clean_master is None:
            return None

        clean_path = Path(self.storage.get_local_path(clean_master.storage_key))
        cap_src = Path(self.storage.get_local_path(captions_asset.storage_key))
        if not clean_path.exists() or not cap_src.exists():
            return None

        import os
        import time

        cap_t0 = time.monotonic()
        fmt = resolve_production_format(production)
        worker_id = f"{socket.gethostname()}-{os.getpid()}-cap-{uuid.uuid4().hex[:6]}"
        lease_handle = RenderSlotLeaseManager.acquire(
            self.db,
            host_key=self.settings.render_host_key,
            worker_id=worker_id,
            production_id=production.id,
            max_concurrency=self.settings.max_render_concurrency,
            lease_seconds=self.settings.render_lease_seconds,
        )
        run = AgentRun(
            owner_user_id=production.owner_user_id,
            production_id=production.id,
            worker_name=self.worker_name,
            stage="VIDEO_EDITING",
            provider="ffmpeg",
            model="fast_caption_reburn",
            status="running",
            input_summary={
                "clean_master_id": str(clean_master.id),
                "captions_asset_id": str(captions_asset.id),
                "output_format": getattr(production, "output_format", "shorts_9x16"),
                "render_mode": "fast_caption_reburn",
                "fencing_token": lease_handle.fencing_token,
                "audio_duration_sec": float(clean_master.duration_sec or 0),
                "host_profile": {"cpu_count": os.cpu_count() or 1},
            },
        )
        self.db.add(run)
        self.db.commit()

        staging_dir: Path | None = None
        try:
            staging_root = Path(self.storage.get_local_path(f"staging/{production.id}"))
            est_out = max(10_000_000, int(clean_master.file_size_bytes or 10_000_000))
            check_disk_space_budget(
                staging_root,
                expected_output_bytes=est_out,
                temp_bytes=est_out,
                min_free_bytes=self.settings.min_free_disk_bytes,
            )
            staging_dir = staging_root / f"cap_{lease_handle.fencing_token}_{uuid.uuid4().hex[:8]}"
            staging_dir.mkdir(parents=True, exist_ok=True)
            if True:
                work_dir = staging_dir
                is_ass = captions_asset.asset_type == "captions_ass" or cap_src.suffix.lower() == ".ass"
                if is_ass:
                    cap_local = work_dir / "captions.ass"
                    cap_local.write_bytes(cap_src.read_bytes())
                    escaped = cap_local.as_posix().replace(":", "\\:")
                    vf = f"ass='{escaped}'"
                else:
                    cap_local = work_dir / "captions.srt"
                    cap_local.write_bytes(cap_src.read_bytes())
                    escaped = cap_local.as_posix().replace(":", "\\:")
                    vf = f"subtitles='{escaped}':force_style='FontName=Liberation Sans,FontSize=20,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=3,Alignment=2,MarginV=120'"

                out_mp4 = work_dir / "final_reburn.mp4"
                subprocess.run(
                    [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-i",
                        str(clean_path),
                        "-vf",
                        vf,
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "21",
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "copy",
                        "-movflags",
                        "+faststart",
                        str(out_mp4),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )

                probe = self.probe_media(out_mp4)
                v_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
                a_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), {})
                duration_val = float(probe.get("format", {}).get("duration", 0.0))

                rights = AssetRights(
                    owner_user_id=production.owner_user_id,
                    source_type="channel_owned",
                    licensor_name="channel_production",
                    license_name="Fast caption-rebuilt YouTube master",
                    commercial_use_allowed=True,
                    verified_by_owner=True,
                )
                self.db.add(rights)
                self.db.flush()

                if not RenderSlotLeaseManager.verify_fence(self.db, lease_handle):
                    raise RenderFenceLostError(
                        f"Lost render slot lease (slot={lease_handle.slot_index}, fence={lease_handle.fencing_token}); aborting caption re-burn promotion."
                    )

                final_bytes = out_mp4.read_bytes()
                final_key = f"productions/{production.id}/final/video_{fmt.width}x{fmt.height}.mp4"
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
                    width=int(v_stream.get("width", fmt.width)),
                    height=int(v_stream.get("height", fmt.height)),
                    fps=Decimal("30.00"),
                    codec_video=v_stream.get("codec_name", "h264"),
                    codec_audio=a_stream.get("codec_name", "aac"),
                    sha256=hashlib.sha256(final_bytes).hexdigest(),
                    provider="ffmpeg",
                    model="fast_caption_reburn",
                    is_intermediate=False,
                    ffprobe_metadata=probe,
                )
                self.db.add(final_asset)
                self.db.flush()
                production.final_video_asset_id = final_asset.id
                production.actual_duration_sec = Decimal(str(round(duration_val, 2)))
                production.renderer_metadata = {
                    **(production.renderer_metadata if isinstance(production.renderer_metadata, dict) else {}),
                    "last_render_mode": "fast_caption_reburn",
                    "last_rendered_at": datetime.now(timezone.utc).isoformat(),
                    "format_profile_version": fmt.profile_version,
                    "clean_master_id": str(clean_master.id),
                    "captions_asset_id": str(captions_asset.id),
                    "width": int(final_asset.width or fmt.width),
                    "height": int(final_asset.height or fmt.height),
                    "duration_sec": round(duration_val, 3),
                    "final_video_asset_id": str(final_asset.id),
                }

                run.status = "completed"
                run.completed_at = datetime.now(timezone.utc)
                run.duration_ms = max(1, int(round((time.monotonic() - cap_t0) * 1000)))
                run.output_summary = {
                    "final_video_asset_id": str(final_asset.id),
                    "mode": "fast_caption_reburn",
                    "fencing_token": lease_handle.fencing_token,
                    "duration_sec": duration_val,
                }
                self.db.commit()
                self.db.refresh(final_asset)
                return final_asset
        except Exception as exc:
            self.db.rollback()
            failed_run = self.db.get(AgentRun, run.id)
            if failed_run is not None:
                failed_run.status = "failed"
                failed_run.completed_at = datetime.now(timezone.utc)
                failed_run.error_message = str(exc)
                self.db.commit()
            raise
        finally:
            if staging_dir is not None and staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)
            try:
                RenderSlotLeaseManager.release(self.db, lease_handle)
            except Exception:
                pass
