"""Shared multi-format output profiles (9:16 Shorts + 16:9 Long-Form) across the single production engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

OutputFormatId = Literal["shorts_9x16", "longform_16x9"]


@dataclass(frozen=True)
class FormatProfile:
    """Single source of truth for resolution, duration, caption geometry, and pacing per video format."""

    format_id: OutputFormatId
    label: str
    aspect_ratio: Literal["9:16", "16:9"]
    width: int
    height: int
    fps: int
    min_duration_sec: int
    max_duration_sec: int
    default_duration_sec: int
    min_scenes: int
    max_scenes: int
    words_per_sec: float
    ass_font_size: int
    ass_margin_v: int
    ass_margin_lr: int
    caption_max_words: int
    caption_max_chars: int
    safe_left: int
    safe_right: int
    safe_top: int
    safe_bottom: int
    callout_y: int
    callout_x: int
    callout_width: int
    callout_height: int
    callout_font_size: int
    script_structure: Literal["short_hook_loop", "chaptered_three_act"]


SHORTS_9X16 = FormatProfile(
    format_id="shorts_9x16",
    label="YouTube Short (9:16)",
    aspect_ratio="9:16",
    width=1080,
    height=1920,
    fps=30,
    min_duration_sec=15,
    max_duration_sec=180,
    default_duration_sec=55,
    min_scenes=4,
    max_scenes=16,
    words_per_sec=2.5,
    ass_font_size=72,
    ass_margin_v=340,
    ass_margin_lr=120,
    caption_max_words=3,
    caption_max_chars=24,
    safe_left=90,
    safe_right=990,
    safe_top=390,
    safe_bottom=1420,
    callout_y=245,
    callout_x=90,
    callout_width=900,
    callout_height=92,
    callout_font_size=38,
    script_structure="short_hook_loop",
)

LONGFORM_16X9 = FormatProfile(
    format_id="longform_16x9",
    label="Long-Form Video (16:9)",
    aspect_ratio="16:9",
    width=1920,
    height=1080,
    fps=30,
    min_duration_sec=180,
    max_duration_sec=900,
    default_duration_sec=300,
    min_scenes=12,
    max_scenes=45,
    words_per_sec=2.45,
    ass_font_size=50,
    ass_margin_v=68,
    ass_margin_lr=140,
    caption_max_words=7,
    caption_max_chars=46,
    safe_left=160,
    safe_right=1760,
    safe_top=140,
    safe_bottom=880,
    callout_y=64,
    callout_x=260,
    callout_width=1400,
    callout_height=82,
    callout_font_size=36,
    script_structure="chaptered_three_act",
)

FORMAT_PROFILES: dict[str, FormatProfile] = {
    "shorts_9x16": SHORTS_9X16,
    "longform_16x9": LONGFORM_16X9,
}


def get_format_profile(output_format: str | None = None) -> FormatProfile:
    """Resolve FormatProfile safely, defaulting unknown or empty values to 9:16 Shorts."""
    key = str(output_format or "shorts_9x16").strip().lower()
    return FORMAT_PROFILES.get(key, SHORTS_9X16)


def normalize_output_format(output_format: str | None = None) -> OutputFormatId:
    """Validate and return a canonical format ID."""
    key = str(output_format or "shorts_9x16").strip().lower()
    if key not in FORMAT_PROFILES:
        raise ValueError(f"Unsupported output_format '{output_format}'. Expected one of {sorted(FORMAT_PROFILES)}.")
    return FORMAT_PROFILES[key].format_id


def clamp_duration_for_format(duration_sec: int | None, output_format: str | None = None) -> int:
    """Clamp target duration into the valid range for the selected output format."""
    fmt = get_format_profile(output_format)
    if duration_sec is None:
        return fmt.default_duration_sec
    return max(fmt.min_duration_sec, min(fmt.max_duration_sec, int(duration_sec)))
