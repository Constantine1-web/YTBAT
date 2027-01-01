"""Shared versioned multi-format output profiles (9:16 Shorts + 16:9 Long-Form v1) with immutable snapshots."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Literal

OutputFormatId = Literal["shorts_9x16", "longform_16x9"]
FORMAT_PROFILE_VERSION = "1.0.0"


@dataclass(frozen=True)
class FormatProfile:
    """Single source of truth for resolution, duration, caption geometry, and pacing per video format."""

    profile_version: str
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
    profile_version=FORMAT_PROFILE_VERSION,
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

# Decision D: Long-Form v1 duration range is 180-1800s (3-30 min).
# DB chk_target_duration_range allows 15..7200s as future headroom, never overriding app validation.
LONGFORM_16X9 = FormatProfile(
    profile_version=FORMAT_PROFILE_VERSION,
    format_id="longform_16x9",
    label="Long-Form Video (16:9)",
    aspect_ratio="16:9",
    width=1920,
    height=1080,
    fps=30,
    min_duration_sec=180,
    max_duration_sec=1800,
    default_duration_sec=300,
    min_scenes=12,
    max_scenes=90,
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

_FORMAT_FIELD_NAMES = frozenset(f.name for f in fields(FormatProfile))


def get_format_profile(output_format: str | None = None) -> FormatProfile:
    """Resolve current catalog FormatProfile safely, defaulting unknown or empty values to 9:16 Shorts."""
    key = str(output_format or "shorts_9x16").strip().lower()
    return FORMAT_PROFILES.get(key, SHORTS_9X16)


def normalize_output_format(output_format: str | None = None) -> OutputFormatId:
    """Validate and return a canonical format ID."""
    key = str(output_format or "shorts_9x16").strip().lower()
    if key not in FORMAT_PROFILES:
        raise ValueError(f"Unsupported output_format '{output_format}'. Expected one of {sorted(FORMAT_PROFILES)}.")
    return FORMAT_PROFILES[key].format_id


def validate_duration_for_format(duration_sec: int, output_format: str | None = None) -> int:
    """Strictly validate target duration against the selected format profile's approved range."""
    fmt = get_format_profile(normalize_output_format(output_format))
    val = int(duration_sec)
    if val < fmt.min_duration_sec or val > fmt.max_duration_sec:
        raise ValueError(
            f"{fmt.format_id} target_duration_sec must be between {fmt.min_duration_sec} and {fmt.max_duration_sec} seconds (got {val})."
        )
    return val


def clamp_duration_for_format(duration_sec: int | None, output_format: str | None = None) -> int:
    """Clamp target duration into the valid range for the selected output format."""
    fmt = get_format_profile(output_format)
    if duration_sec is None:
        return fmt.default_duration_sec
    return max(fmt.min_duration_sec, min(fmt.max_duration_sec, int(duration_sec)))


def serialize_format_snapshot(output_format: str | None = None) -> dict[str, Any]:
    """Produce a fresh JSON-serializable snapshot dict to persist immutably on a new Production."""
    return asdict(get_format_profile(normalize_output_format(output_format)))


def deserialize_format_snapshot(
    snapshot: dict[str, Any] | None,
    fallback_format: str | None = None,
) -> FormatProfile:
    """Reconstruct a frozen FormatProfile from persisted format_config_snapshot (never mutating it)."""
    base = get_format_profile(fallback_format)
    if not isinstance(snapshot, dict) or not snapshot:
        return base
    merged = asdict(base)
    for k, v in snapshot.items():
        if k in _FORMAT_FIELD_NAMES and v is not None:
            merged[k] = v
    return FormatProfile(**merged)


def resolve_production_format(production: Any) -> FormatProfile:
    """Resolve a production's authoritative format from its immutable snapshot (fallback for legacy fixtures)."""
    snap = getattr(production, "format_config_snapshot", None)
    fmt_id = getattr(production, "output_format", "shorts_9x16")
    return deserialize_format_snapshot(snap if isinstance(snap, dict) and snap else None, fallback_format=fmt_id)
