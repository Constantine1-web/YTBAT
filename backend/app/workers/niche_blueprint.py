"""Intelligent Niche Blueprint Analyzer: detects niche archetype & derives editing, cut, voice, color, music, SFX & caption specs."""

from __future__ import annotations

import copy
import logging
import re
from typing import Any

from pydantic import BaseModel, Field

from app.providers.factory import get_llm_provider

logger = logging.getLogger("ytbat.niche_blueprint")

VALID_TRANSITIONS = frozenset({"cut", "crossfade", "fade", "slide_left", "slide_right", "wipe_left", "fade_black"})
VALID_MOTIONS = frozenset({"zoom_in", "zoom_out", "pan_left", "pan_right", "tilt_up", "static"})
VALID_CUT_STYLES = frozenset({"snappy_hard_cuts", "kinetic_slides", "smooth_dissolves", "dramatic_fades"})
VALID_SFX_PALETTES = frozenset({"voxel_pop", "vox_editorial", "cinematic_riser", "sharp_whoosh", "subtle_click"})
VALID_ANIMATION_PRESETS = frozenset(
    {"editorial_cutout", "bold_vector_pop", "noir_slow_push", "kinetic_whip", "cosmic_parallax"}
)

DEFAULT_PALETTE_BY_ARCHETYPE: dict[str, dict[str, str]] = {
    "vox_editorial": {
        "bg": "#EFECE4",
        "bg_alt": "#13161E",
        "ink": "#18181B",
        "ink_alt": "#F3F1F8",
        "accent": "#FACC15",
        "secondary": "#2563EB",
    },
    "voxel_3d": {
        "bg": "#111827",
        "bg_alt": "#0F172A",
        "ink": "#F8FAFC",
        "ink_alt": "#F8FAFC",
        "accent": "#2CE5A0",
        "secondary": "#38BDF8",
    },
    "mystery_thriller": {
        "bg": "#0D1017",
        "bg_alt": "#161922",
        "ink": "#F1F5F9",
        "ink_alt": "#F1F5F9",
        "accent": "#EF4444",
        "secondary": "#F59E0B",
    },
    "true_crime_forensic": {
        "bg": "#121316",
        "bg_alt": "#1B1E24",
        "ink": "#E2E8F0",
        "ink_alt": "#E2E8F0",
        "accent": "#F59E0B",
        "secondary": "#DC2626",
    },
    "science_space": {
        "bg": "#0B1226",
        "bg_alt": "#131D3B",
        "ink": "#F8FAFC",
        "ink_alt": "#F8FAFC",
        "accent": "#38BDF8",
        "secondary": "#FACC15",
    },
    "finance_business": {
        "bg": "#0E1116",
        "bg_alt": "#F3F4F6",
        "ink": "#F8FAFC",
        "ink_alt": "#111827",
        "accent": "#2CE5A0",
        "secondary": "#3B82F6",
    },
    "history_documentary": {
        "bg": "#EAE2D3",
        "bg_alt": "#1A1714",
        "ink": "#1C1917",
        "ink_alt": "#FAF5EE",
        "accent": "#F59E0B",
        "secondary": "#991B1B",
    },
    "motivation_stoic": {
        "bg": "#0C0C0F",
        "bg_alt": "#17171C",
        "ink": "#F4F4F5",
        "ink_alt": "#F4F4F5",
        "accent": "#E4E4E7",
        "secondary": "#71717A",
    },
    "gaming_anime": {
        "bg": "#140F2D",
        "bg_alt": "#0D1B2A",
        "ink": "#F8FAFC",
        "ink_alt": "#F8FAFC",
        "accent": "#F43F5E",
        "secondary": "#22D3EE",
    },
    "tech_engineering": {
        "bg": "#0F172A",
        "bg_alt": "#1E293B",
        "ink": "#F8FAFC",
        "ink_alt": "#F8FAFC",
        "accent": "#38BDF8",
        "secondary": "#FACC15",
    },
    "food_lifestyle": {
        "bg": "#FBF6EE",
        "bg_alt": "#1F2421",
        "ink": "#1C1917",
        "ink_alt": "#FAF8F4",
        "accent": "#10B981",
        "secondary": "#F59E0B",
    },
    "custom_editorial": {
        "bg": "#13161E",
        "bg_alt": "#EFECE4",
        "ink": "#F3F1F8",
        "ink_alt": "#18181B",
        "accent": "#FACC15",
        "secondary": "#3B82F6",
    },
}

DEFAULT_ANIMATION_BY_ARCHETYPE: dict[str, str] = {
    "vox_editorial": "editorial_cutout",
    "voxel_3d": "bold_vector_pop",
    "mystery_thriller": "noir_slow_push",
    "true_crime_forensic": "noir_slow_push",
    "science_space": "cosmic_parallax",
    "finance_business": "kinetic_whip",
    "history_documentary": "editorial_cutout",
    "motivation_stoic": "noir_slow_push",
    "gaming_anime": "bold_vector_pop",
    "tech_engineering": "cosmic_parallax",
    "food_lifestyle": "bold_vector_pop",
    "custom_editorial": "editorial_cutout",
}

# Strict FFmpeg color-grade allowlist so LLM output can never inject unsafe filter syntax
SAFE_COLOR_GRADES: dict[str, str] = {
    "vox_editorial": "eq=contrast=1.08:saturation=1.04:brightness=0.005,vignette=PI/7",
    "voxel_vibrant": "eq=contrast=1.10:saturation=1.22:brightness=0.01,vignette=PI/7",
    "mystery_noir": "eq=contrast=1.16:saturation=0.82:brightness=-0.035,vignette=PI/4.5",
    "crime_desaturated": "eq=contrast=1.18:saturation=0.72:brightness=-0.04,vignette=PI/4",
    "science_crisp": "eq=contrast=1.09:saturation=1.14:brightness=0.00,vignette=PI/6.5",
    "finance_clean": "eq=contrast=1.08:saturation=1.06:brightness=0.01,vignette=PI/7",
    "history_archival": "eq=contrast=1.08:saturation=0.88:brightness=-0.02,vignette=PI/5.5",
    "stoic_moody": "eq=contrast=1.14:saturation=0.78:brightness=-0.03,vignette=PI/5",
    "gaming_punchy": "eq=contrast=1.12:saturation=1.26:brightness=0.015,vignette=PI/7",
    "tech_sleek": "eq=contrast=1.08:saturation=1.04:brightness=-0.005,vignette=PI/6.5",
    "lifestyle_warm": "eq=contrast=1.05:saturation=1.12:brightness=0.02,vignette=PI/8",
    "editorial_neutral": "eq=contrast=1.06:saturation=1.07:brightness=-0.015,vignette=PI/6",
}

ARCHETYPE_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "vox_editorial": {
        "detected_category": "Vox-Style Investigative Animation",
        "style_summary": "Journalistic Vox-style motion graphics pairing real archival cutouts, animated yellow highlighter callouts, graph-paper editorial frames, crisp 3.6s cuts, and tactile shutter/paper SFX.",
        "target_audience": "Curious viewers who love Vox-style visual journalism, deep explainers, and clever investigative storytelling",
        "editorial_direction": "Explain the hidden system behind every story using verified primary records, maps, archival photos, and sharp visual comparisons. Open with a surprising premise in under 3 seconds.",
        "hook_formula": "Open with an intriguing real-world puzzle or surprising pattern, then promise to break down how it actually works visually.",
        "pacing_profile": {
            "avg_scene_duration_sec": 3.6,
            "target_duration_sec": 52,
            "cut_style": "kinetic_slides",
            "xfade_duration_sec": 0.16,
            "preferred_transitions": ["slide_left", "wipe_left", "cut", "crossfade"],
            "preferred_motions": ["zoom_in", "pan_right", "zoom_out", "pan_left"],
            "zoom_intensity": 0.13,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-AndrewMultilingualNeural",
            "speaking_rate": 1.03,
            "pitch": 0.0,
            "tone_keywords": "curious, journalistic, crisp, engaging",
        },
        "visual_style": {
            "visual_style_guide": "Vox-style investigative journalism visual: real archival photograph, historical map, documentary scene, or clear real-world subject with uncluttered center framing, no text, no watermarks",
            "color_grade_key": "vox_editorial",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["vox_editorial"],
            "progress_bar_hex": "#FACC15",
            "is_voxel": False,
            "is_vox": True,
        },
        "audio_and_sfx": {
            "music_mood_query": "minimal electronic",
            "sfx_palette": "vox_editorial",
            "music_volume": 0.30,
        },
        "caption_style": {
            "highlight_color_bgr": "&H0015CCFA&",
            "words_per_beat": 3,
            "uppercase": True,
        },
    },
    "voxel_3d": {
        "detected_category": "3D Voxel Animated Storytelling",
        "style_summary": "Crisp isometric 3D voxel worlds paired with bouncy pop transitions, energetic pacing, and playful sound design that stops the Shorts scroll.",
        "target_audience": "Curious Shorts viewers who love stylized 3D animation, miniature worlds, and fast visual storytelling",
        "editorial_direction": "Build every story as a miniature 3D voxel diorama with a bold visual hook under 2 seconds, snappy visual cuts every ~3.5 seconds, and vivid concrete details.",
        "hook_formula": "Open with a surprising scale contrast or miniature reveal in the first 10 words, followed by immediate stakes.",
        "pacing_profile": {
            "avg_scene_duration_sec": 3.5,
            "target_duration_sec": 50,
            "cut_style": "kinetic_slides",
            "xfade_duration_sec": 0.18,
            "preferred_transitions": ["slide_left", "slide_right", "wipe_left", "crossfade"],
            "preferred_motions": ["zoom_in", "pan_right", "zoom_out", "tilt_up"],
            "zoom_intensity": 0.14,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-AndrewMultilingualNeural",
            "speaking_rate": 1.04,
            "pitch": 0.0,
            "tone_keywords": "vivid, playful, crisp, curious",
        },
        "visual_style": {
            "visual_style_guide": "3D isometric voxel art diorama, crisp cubic blocks, vibrant miniature lighting, center-framed 9:16 composition, no text, no watermarks",
            "color_grade_key": "voxel_vibrant",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["voxel_vibrant"],
            "progress_bar_hex": "#2CE5A0",
            "is_voxel": True,
        },
        "audio_and_sfx": {
            "music_mood_query": "upbeat electronic",
            "sfx_palette": "voxel_pop",
            "music_volume": 0.32,
        },
        "caption_style": {
            "highlight_color_bgr": "&H00A0E52C&",
            "words_per_beat": 3,
            "uppercase": True,
        },
    },
    "mystery_thriller": {
        "detected_category": "Dark Mystery & Unexplained Thriller",
        "style_summary": "Slow-burn atmospheric suspense with deep authoritative narration, high-contrast noir grading, dramatic fades, and rising tension cues.",
        "target_audience": "Adults drawn to unexplained phenomena, eerie secrets, and late-night investigative storytelling",
        "editorial_direction": "Build tension from verified anomalies and primary clues; avoid cheesy clickbait and hold back the twist until the final 6 seconds.",
        "hook_formula": "Lead with one eerie, verified contradiction or timestamp that demands an explanation.",
        "pacing_profile": {
            "avg_scene_duration_sec": 4.8,
            "target_duration_sec": 55,
            "cut_style": "dramatic_fades",
            "xfade_duration_sec": 0.34,
            "preferred_transitions": ["fade_black", "crossfade", "fade"],
            "preferred_motions": ["zoom_in", "pan_left", "zoom_out"],
            "zoom_intensity": 0.11,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-ChristopherNeural",
            "speaking_rate": 0.96,
            "pitch": -1.5,
            "tone_keywords": "ominous, calm, forensic, gripping",
        },
        "visual_style": {
            "visual_style_guide": "Moody high-contrast 9:16 thriller cinematography, dramatic rim lighting, deep shadows, uncluttered center subject, no text, no watermarks",
            "color_grade_key": "mystery_noir",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["mystery_noir"],
            "progress_bar_hex": "#EF4444",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "dark suspense",
            "sfx_palette": "cinematic_riser",
            "music_volume": 0.30,
        },
        "caption_style": {
            "highlight_color_bgr": "&H004444EF&",
            "words_per_beat": 2,
            "uppercase": True,
        },
    },
    "true_crime_forensic": {
        "detected_category": "True Crime & Forensic Breakdown",
        "style_summary": "Documentary-grade case reconstruction using desaturated noir contrast, deliberate cuts, crisp timestamp pacing, and restrained riser SFX.",
        "target_audience": "True crime and investigative documentary viewers who value verified timelines and factual restraint",
        "editorial_direction": "Stick strictly to documented public records, court filings, and verified timelines. Never glorify violence or speculate recklessly.",
        "hook_formula": "Open with the single piece of overlooked physical evidence that broke the case open.",
        "pacing_profile": {
            "avg_scene_duration_sec": 4.6,
            "target_duration_sec": 58,
            "cut_style": "dramatic_fades",
            "xfade_duration_sec": 0.30,
            "preferred_transitions": ["fade_black", "crossfade", "cut"],
            "preferred_motions": ["zoom_in", "pan_right", "zoom_out"],
            "zoom_intensity": 0.10,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-ChristopherNeural",
            "speaking_rate": 0.98,
            "pitch": -1.0,
            "tone_keywords": "serious, measured, investigative, clear",
        },
        "visual_style": {
            "visual_style_guide": "Desaturated archival 9:16 crime documentary aesthetic, cool slate shadows, crisp evidence framing, no text, no watermarks",
            "color_grade_key": "crime_desaturated",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["crime_desaturated"],
            "progress_bar_hex": "#F59E0B",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "eerie drone",
            "sfx_palette": "cinematic_riser",
            "music_volume": 0.27,
        },
        "caption_style": {
            "highlight_color_bgr": "&H0015CCFF&",
            "words_per_beat": 3,
            "uppercase": True,
        },
    },
    "science_space": {
        "detected_category": "Science & Space Explainers",
        "style_summary": "Crisp, awe-driven visual explainers with dynamic zoom transitions, clear modern narration, and electronic ambient beds that keep complex concepts effortless.",
        "target_audience": "Science-curious learners drawn to space anomalies, physics paradoxes, and mind-bending scale",
        "editorial_direction": "Translate peer-reviewed science into intuitive visual analogies with clean numbers and zero hype distortion.",
        "hook_formula": "Open with a counter-intuitive physical fact or cosmic scale comparison in under 3 seconds.",
        "pacing_profile": {
            "avg_scene_duration_sec": 3.8,
            "target_duration_sec": 52,
            "cut_style": "smooth_dissolves",
            "xfade_duration_sec": 0.24,
            "preferred_transitions": ["crossfade", "fade", "slide_left"],
            "preferred_motions": ["zoom_out", "zoom_in", "tilt_up", "pan_right"],
            "zoom_intensity": 0.13,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-AvaMultilingualNeural",
            "speaking_rate": 1.03,
            "pitch": 0.0,
            "tone_keywords": "curious, lucid, awe-inspired, crisp",
        },
        "visual_style": {
            "visual_style_guide": "Crisp high-resolution 9:16 space and science visualization, clean dark backgrounds, vibrant focal subjects, no text, no watermarks",
            "color_grade_key": "science_crisp",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["science_crisp"],
            "progress_bar_hex": "#60A5FA",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "electronic ambient",
            "sfx_palette": "sharp_whoosh",
            "music_volume": 0.30,
        },
        "caption_style": {
            "highlight_color_bgr": "&H00FAA560&",
            "words_per_beat": 3,
            "uppercase": True,
        },
    },
    "finance_business": {
        "detected_category": "High-Velocity Finance & Business",
        "style_summary": "Rapid 3.2s punchy cuts, energetic authority narration, crisp minimal lighting, and tight click SFX designed for maximum retention and saves.",
        "target_audience": "Ambitious professionals, founders, and retail investors looking for sharp business breakdowns",
        "editorial_direction": "Anchor every takeaway in concrete numbers, unit economics, or verifiable company history without giving personal financial advice.",
        "hook_formula": "Open with a surprising dollar figure, margin gap, or business mistake right away.",
        "pacing_profile": {
            "avg_scene_duration_sec": 3.2,
            "target_duration_sec": 45,
            "cut_style": "snappy_hard_cuts",
            "xfade_duration_sec": 0.14,
            "preferred_transitions": ["cut", "slide_left", "wipe_left"],
            "preferred_motions": ["zoom_in", "pan_right", "pan_left"],
            "zoom_intensity": 0.14,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-GuyNeural",
            "speaking_rate": 1.07,
            "pitch": 0.0,
            "tone_keywords": "sharp, confident, fast, analytical",
        },
        "visual_style": {
            "visual_style_guide": "Sleek modern editorial 9:16 business visuals, crisp contrast, clean architectural geometry, no text, no watermarks",
            "color_grade_key": "finance_clean",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["finance_clean"],
            "progress_bar_hex": "#2CE5A0",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "corporate minimal",
            "sfx_palette": "subtle_click",
            "music_volume": 0.28,
        },
        "caption_style": {
            "highlight_color_bgr": "&H00A0E52C&",
            "words_per_beat": 3,
            "uppercase": True,
        },
    },
    "history_documentary": {
        "detected_category": "Cinematic History & Archives",
        "style_summary": "Story-driven archival pacing with resonant British documentary narration, restrained warm contrast, smooth crossfades, and cinematic ambient beds.",
        "target_audience": "History enthusiasts who appreciate primary sources, surprising turning points, and crisp narrative arcs",
        "editorial_direction": "Bring historical moments to life through verified dates, letters, and trade-offs while separating myth from documented fact.",
        "hook_formula": "Open in medias res on a single decisive minute that changed an empire or event.",
        "pacing_profile": {
            "avg_scene_duration_sec": 4.4,
            "target_duration_sec": 55,
            "cut_style": "smooth_dissolves",
            "xfade_duration_sec": 0.30,
            "preferred_transitions": ["crossfade", "fade", "fade_black"],
            "preferred_motions": ["pan_right", "zoom_in", "pan_left", "zoom_out"],
            "zoom_intensity": 0.11,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-GB-RyanNeural",
            "speaking_rate": 0.99,
            "pitch": -0.5,
            "tone_keywords": "authoritative, warm, narrative, timeless",
        },
        "visual_style": {
            "visual_style_guide": "Cinematic archival 9:16 documentary framing, dramatic warm highlights, rich historical textures, no text, no watermarks",
            "color_grade_key": "history_archival",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["history_archival"],
            "progress_bar_hex": "#F59E0B",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "cinematic documentary",
            "sfx_palette": "cinematic_riser",
            "music_volume": 0.30,
        },
        "caption_style": {
            "highlight_color_bgr": "&H0015CCFF&",
            "words_per_beat": 3,
            "uppercase": True,
        },
    },
    "motivation_stoic": {
        "detected_category": "Stoic Mindset & Self-Mastery",
        "style_summary": "Measured, deep voiceover with moody high-contrast imagery, slow deliberate fades, and sparse atmospheric music that leaves room for words to land.",
        "target_audience": "Self-improvement viewers seeking calm, grounded discipline insights over generic hype",
        "editorial_direction": "Ground every message in concrete historical thinkers, psychology, or real discipline habits rather than empty slogans.",
        "hook_formula": "Open with one blunt truth that challenges the viewer's comfort zone.",
        "pacing_profile": {
            "avg_scene_duration_sec": 4.6,
            "target_duration_sec": 48,
            "cut_style": "dramatic_fades",
            "xfade_duration_sec": 0.35,
            "preferred_transitions": ["fade_black", "fade", "crossfade"],
            "preferred_motions": ["zoom_in", "tilt_up", "zoom_out"],
            "zoom_intensity": 0.09,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-ChristopherNeural",
            "speaking_rate": 0.95,
            "pitch": -2.0,
            "tone_keywords": "deep, calm, resolute, reflective",
        },
        "visual_style": {
            "visual_style_guide": "Minimalist moody 9:16 portrait and silhouette photography, stark chiaroscuro lighting, calm center composition, no text, no watermarks",
            "color_grade_key": "stoic_moody",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["stoic_moody"],
            "progress_bar_hex": "#F5F5F7",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "calm ambient",
            "sfx_palette": "subtle_click",
            "music_volume": 0.28,
        },
        "caption_style": {
            "highlight_color_bgr": "&H00FFFFFF&",
            "words_per_beat": 2,
            "uppercase": True,
        },
    },
    "gaming_anime": {
        "detected_category": "High-Energy Gaming & Anime Lore",
        "style_summary": "Ultra-fast 2.9s kinetic cuts, punchy creator narration, vibrant saturated grading, and energetic pop/whoosh SFX matched to rapid reveals.",
        "target_audience": "Gaming and anime fans craving hidden mechanics, lore secrets, and fast-paced breakdowns",
        "editorial_direction": "Dive straight into the mechanic, easter egg, or plot twist with passionate creator rhythm and visual callbacks.",
        "hook_formula": "Open with a bold lore claim or hidden detail 99% of players/viewers missed.",
        "pacing_profile": {
            "avg_scene_duration_sec": 2.9,
            "target_duration_sec": 42,
            "cut_style": "snappy_hard_cuts",
            "xfade_duration_sec": 0.12,
            "preferred_transitions": ["cut", "slide_left", "slide_right", "wipe_left"],
            "preferred_motions": ["zoom_in", "pan_right", "pan_left", "zoom_out"],
            "zoom_intensity": 0.16,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-GuyNeural",
            "speaking_rate": 1.08,
            "pitch": 0.5,
            "tone_keywords": "energetic, punchy, expressive, quick",
        },
        "visual_style": {
            "visual_style_guide": "Vibrant stylized 9:16 gaming and anime-inspired art direction, dynamic lighting, sharp center action, no text, no watermarks",
            "color_grade_key": "gaming_punchy",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["gaming_punchy"],
            "progress_bar_hex": "#EF4444",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "upbeat electronic",
            "sfx_palette": "voxel_pop",
            "music_volume": 0.36,
        },
        "caption_style": {
            "highlight_color_bgr": "&H0015CCFF&",
            "words_per_beat": 2,
            "uppercase": True,
        },
    },
    "tech_engineering": {
        "detected_category": "Tech & Engineering Breakdowns",
        "style_summary": "Tight 3.6s technical cuts, crisp modern narrator, sleek cool contrast, and subtle whoosh transitions tuned for clarity and replayability.",
        "target_audience": "Builders, engineers, and tech-curious viewers who love seeing how extreme systems actually work",
        "editorial_direction": "Break down physical constraints, engineering trade-offs, and clever breakthroughs with clean visual metaphors.",
        "hook_formula": "Open with the single crazy constraint that nearly broke the design.",
        "pacing_profile": {
            "avg_scene_duration_sec": 3.6,
            "target_duration_sec": 50,
            "cut_style": "kinetic_slides",
            "xfade_duration_sec": 0.18,
            "preferred_transitions": ["slide_left", "wipe_left", "crossfade"],
            "preferred_motions": ["zoom_in", "pan_right", "tilt_up"],
            "zoom_intensity": 0.12,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-AvaMultilingualNeural",
            "speaking_rate": 1.04,
            "pitch": 0.0,
            "tone_keywords": "clear, sharp, technical, engaging",
        },
        "visual_style": {
            "visual_style_guide": "Sleek modern 9:16 industrial and engineering visuals, clean studio lighting, cutaway detail focus, no text, no watermarks",
            "color_grade_key": "tech_sleek",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["tech_sleek"],
            "progress_bar_hex": "#60A5FA",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "electronic ambient",
            "sfx_palette": "sharp_whoosh",
            "music_volume": 0.30,
        },
        "caption_style": {
            "highlight_color_bgr": "&H00FAA560&",
            "words_per_beat": 3,
            "uppercase": True,
        },
    },
    "food_lifestyle": {
        "detected_category": "Warm Lifestyle, Nature & Craft",
        "style_summary": "Inviting warm color grade, natural storytelling voice, fluid dissolves, and relaxed ambient audio that feels human and tactile.",
        "target_audience": "Everyday Shorts viewers drawn to cozy visuals, food craft, travel stories, and nature wonders",
        "editorial_direction": "Focus on sensory details, origin stories, and simple surprising facts without rushing the visual moment.",
        "hook_formula": "Open with a vivid sensory detail or unexpected origin behind an everyday favorite.",
        "pacing_profile": {
            "avg_scene_duration_sec": 4.2,
            "target_duration_sec": 48,
            "cut_style": "smooth_dissolves",
            "xfade_duration_sec": 0.28,
            "preferred_transitions": ["crossfade", "fade"],
            "preferred_motions": ["pan_right", "zoom_in", "tilt_up"],
            "zoom_intensity": 0.09,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-AriaNeural",
            "speaking_rate": 1.0,
            "pitch": 0.0,
            "tone_keywords": "warm, inviting, conversational, vivid",
        },
        "visual_style": {
            "visual_style_guide": "Warm natural-light 9:16 lifestyle cinematography, inviting textures, crisp center framing, no text, no watermarks",
            "color_grade_key": "lifestyle_warm",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["lifestyle_warm"],
            "progress_bar_hex": "#2CE5A0",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "calm ambient",
            "sfx_palette": "subtle_click",
            "music_volume": 0.30,
        },
        "caption_style": {
            "highlight_color_bgr": "&H0015CCFF&",
            "words_per_beat": 3,
            "uppercase": False,
        },
    },
    "custom_editorial": {
        "detected_category": "Modern Editorial Shorts",
        "style_summary": "Balanced 4.0s narrative pacing with crisp neutral grading, natural storytelling narration, varied Ken Burns motion, and voice-ducked ambient music.",
        "target_audience": "Curious Shorts viewers looking for original, tightly edited visual stories",
        "editorial_direction": "Open with a clear hook under 3 seconds, vary every scene's visual framing, and back key claims with real sources.",
        "hook_formula": "Open with a sharp surprising question or concrete fact that sets up a payoff.",
        "pacing_profile": {
            "avg_scene_duration_sec": 4.0,
            "target_duration_sec": 52,
            "cut_style": "kinetic_slides",
            "xfade_duration_sec": 0.24,
            "preferred_transitions": ["crossfade", "fade", "slide_left"],
            "preferred_motions": ["zoom_in", "pan_right", "zoom_out", "pan_left"],
            "zoom_intensity": 0.12,
        },
        "voice_profile": {
            "provider": "kokoro_tts",
            "voice_name": "en-US-AndrewMultilingualNeural",
            "speaking_rate": 1.02,
            "pitch": 0.0,
            "tone_keywords": "clear, curious, engaging, natural",
        },
        "visual_style": {
            "visual_style_guide": "Crisp high-contrast 9:16 editorial visual storytelling with uncluttered center composition, no text, no watermarks",
            "color_grade_key": "editorial_neutral",
            "color_grade_ffmpeg": SAFE_COLOR_GRADES["editorial_neutral"],
            "progress_bar_hex": "#F5F5F7",
            "is_voxel": False,
        },
        "audio_and_sfx": {
            "music_mood_query": "cinematic ambient",
            "sfx_palette": "sharp_whoosh",
            "music_volume": 0.32,
        },
        "caption_style": {
            "highlight_color_bgr": "&H0015CCFF&",
            "words_per_beat": 3,
            "uppercase": True,
        },
    },
}

ARCHETYPE_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("vox_editorial", ("vox animation", "vox style", "vox-style", "vox", "visual journalism", "explainer journalism", "investigative explainer", "map explainer", "visual essay", "editorial motion graphics")),
    ("voxel_3d", ("voxel", "3d block", "isometric block", "minecraft", "magicavoxel", "cubic animation")),
    ("true_crime_forensic", ("true crime", "murder", "forensic", "cold case", "serial", "detective", "court", "heist", "investigation")),
    ("mystery_thriller", ("conspiracy", "mystery", "mysteries", "unexplained", "secret", "covert", "declassified", "paranormal", "ghost", "horror", "eerie", "creepy", "thriller")),
    ("finance_business", ("finance", "money", "investing", "stock", "crypto", "business", "startup", "economy", "wealth", "millionaire", "side hustle", "saas", "market")),
    ("gaming_anime", ("gaming", "video game", "esports", "anime", "manga", "speedrun", "lore", "boss fight", "roblox", "gta", "elden ring")),
    ("science_space", ("space", "nasa", "physics", "quantum", "cosmos", "galaxy", "black hole", "biology", "science", "chemistry", "universe", "astronomy")),
    ("tech_engineering", ("engineering", "mega-project", "megastructure", "ai", "robot", "hardware", "code", "software", "chip", "submarine", "aviation", "rocket", "tech")),
    ("motivation_stoic", ("stoic", "discipline", "motivation", "mindset", "philosophy", "self-improvement", "productivity", "habit", "psychology", "marcus aurelius")),
    ("history_documentary", ("history", "ancient", "empire", "rome", "war", "medieval", "century", "dynasty", "archival", "civilization", "ww2", "egypt")),
    ("food_lifestyle", ("food", "cooking", "recipe", "travel", "nature", "wildlife", "ocean", "forest", "cozy", "coffee", "wellness", "fitness", "fashion")),
]


class NicheRefinementOutput(BaseModel):
    detected_category: str = Field(max_length=80)
    style_summary: str = Field(max_length=360)
    target_audience: str = Field(max_length=260)
    editorial_direction: str = Field(max_length=400)
    hook_formula: str = Field(max_length=240)
    visual_style_guide: str = Field(max_length=350)
    visual_treatment_notes: str = Field(
        default="",
        max_length=450,
        description="Concrete illustration & multi-layer motion-graphics recipe replicating the researched style.",
    )
    animation_preset: str = Field(default="editorial_cutout")
    palette_bg_hex: str = Field(default="#13161E")
    palette_ink_hex: str = Field(default="#F3F1F8")
    palette_accent_hex: str = Field(default="#FACC15")
    palette_secondary_hex: str = Field(default="#38BDF8")
    tone_keywords: str = Field(max_length=140)
    music_mood_query: str = Field(max_length=40)
    avg_scene_duration_sec: float = Field(ge=2.6, le=6.0)
    target_duration_sec: int = Field(ge=30, le=90)
    cut_style: str = Field(default="kinetic_slides")
    sfx_palette: str = Field(default="sharp_whoosh")
    speaking_rate: float = Field(ge=0.92, le=1.10)


def detect_niche_archetype(niche: str, description: str = "", visual_hint: str = "") -> str:
    """Classify any free-text niche string into the closest production archetype."""
    text = f"{niche} {description} {visual_hint}".lower()
    # Check word-bounded 'vox' carefully so 'voxel' NEVER collides with 'vox'
    has_vox = bool(re.search(r"\bvox\b", text)) or any(
        tok in text
        for tok in ("visual journalism", "explainer journalism", "investigative explainer", "map explainer", "visual essay", "editorial motion graphics")
    )
    has_voxel = any(tok in text for tok in ("voxel", "magicavoxel", "isometric block", "3d block"))
    if has_vox and not has_voxel:
        return "vox_editorial"
    if has_voxel:
        return "voxel_3d"
    best_arch = "custom_editorial"
    best_score = 0
    for arch, keywords in ARCHETYPE_KEYWORDS:
        hits = sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", text))
        if hits > best_score:
            best_score = hits
            best_arch = arch
    return best_arch


def build_deterministic_blueprint(
    niche: str,
    description: str = "",
    visual_hint: str = "",
) -> dict[str, Any]:
    """Build a complete, safe NicheBlueprint without any network/LLM call."""
    arch = detect_niche_archetype(niche, description, visual_hint)
    base = copy.deepcopy(ARCHETYPE_BLUEPRINTS[arch])
    clean_niche = (niche or "Modern Shorts").strip()
    low_all = f"{clean_niche} {description} {visual_hint}".lower()
    is_vox = arch == "vox_editorial" or bool(re.search(r"\bvox\b", low_all))
    is_voxel = (arch == "voxel_3d" or "voxel" in low_all) and not is_vox
    base["niche"] = clean_niche
    base["archetype"] = arch
    base["reference_style"] = (visual_hint or "").strip()
    base["analysis_source"] = "archetype_engine"
    base["animation_preset"] = DEFAULT_ANIMATION_BY_ARCHETYPE.get(arch, "editorial_cutout")
    base["palette_colors"] = copy.deepcopy(DEFAULT_PALETTE_BY_ARCHETYPE.get(arch, DEFAULT_PALETTE_BY_ARCHETYPE["custom_editorial"]))
    base["visual_treatment_notes"] = base["visual_style"]["visual_style_guide"]
    base["style_sources"] = []
    base["visual_style"]["is_voxel"] = is_voxel
    base["visual_style"]["is_vox"] = is_vox
    if is_voxel and "voxel" not in base["visual_style"]["visual_style_guide"].lower():
        base["visual_style"]["visual_style_guide"] = (
            "3D isometric voxel art diorama, crisp cubic blocks, vibrant miniature lighting, "
            "center-framed 9:16 composition, no text, no watermarks"
        )
        base["audio_and_sfx"]["sfx_palette"] = "voxel_pop"
    if description.strip() and arch == "custom_editorial":
        base["editorial_direction"] = description.strip()[:400]
    return base


def _sanitize_blueprint(raw: dict[str, Any], fallback_niche: str) -> dict[str, Any]:
    """Guarantee every FFmpeg/voice/transition field inside a blueprint is safe and valid."""
    merged = build_deterministic_blueprint(raw.get("niche") or fallback_niche)
    if isinstance(raw.get("archetype"), str) and raw["archetype"] in ARCHETYPE_BLUEPRINTS:
        merged = copy.deepcopy(ARCHETYPE_BLUEPRINTS[raw["archetype"]])
        merged["archetype"] = raw["archetype"]
        merged["niche"] = str(raw.get("niche") or fallback_niche).strip()

    for top_key in (
        "detected_category",
        "style_summary",
        "target_audience",
        "editorial_direction",
        "hook_formula",
        "reference_style",
        "visual_treatment_notes",
        "analysis_source",
    ):
        if isinstance(raw.get(top_key), str) and raw[top_key].strip():
            merged[top_key] = raw[top_key].strip()[:500]

    if raw.get("animation_preset") in VALID_ANIMATION_PRESETS:
        merged["animation_preset"] = raw["animation_preset"]

    if isinstance(raw.get("palette_colors"), dict):
        pal_out = copy.deepcopy(merged.get("palette_colors") or DEFAULT_PALETTE_BY_ARCHETYPE["custom_editorial"])
        for k in ("bg", "bg_alt", "ink", "ink_alt", "accent", "secondary"):
            v = raw["palette_colors"].get(k)
            if isinstance(v, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", v):
                pal_out[k] = v
        merged["palette_colors"] = pal_out

    if isinstance(raw.get("style_sources"), list):
        safe_sources = []
        for src in raw["style_sources"][:8]:
            if isinstance(src, dict) and src.get("title") and src.get("url"):
                safe_sources.append(
                    {
                        "title": str(src["title"])[:160],
                        "url": str(src["url"])[:400],
                        "source": str(src.get("source") or "Web")[:40],
                        "duration": str(src.get("duration") or "")[:20],
                        "snippet": str(src.get("snippet") or "")[:360],
                    }
                )
        merged["style_sources"] = safe_sources

    p_in = raw.get("pacing_profile") if isinstance(raw.get("pacing_profile"), dict) else {}
    p_out = merged["pacing_profile"]
    if p_in.get("avg_scene_duration_sec") is not None:
        p_out["avg_scene_duration_sec"] = round(max(2.6, min(6.0, float(p_in["avg_scene_duration_sec"]))), 2)
    if p_in.get("target_duration_sec") is not None:
        p_out["target_duration_sec"] = int(max(25, min(180, int(p_in["target_duration_sec"]))))
    if p_in.get("xfade_duration_sec") is not None:
        p_out["xfade_duration_sec"] = round(max(0.10, min(0.40, float(p_in["xfade_duration_sec"]))), 2)
    if p_in.get("zoom_intensity") is not None:
        p_out["zoom_intensity"] = round(max(0.06, min(0.18, float(p_in["zoom_intensity"]))), 2)
    if p_in.get("cut_style") in VALID_CUT_STYLES:
        p_out["cut_style"] = p_in["cut_style"]
    if isinstance(p_in.get("preferred_transitions"), list):
        filtered = [t for t in p_in["preferred_transitions"] if t in VALID_TRANSITIONS]
        if filtered:
            p_out["preferred_transitions"] = filtered
    if isinstance(p_in.get("preferred_motions"), list):
        filtered = [m for m in p_in["preferred_motions"] if m in VALID_MOTIONS]
        if filtered:
            p_out["preferred_motions"] = filtered

    v_in = raw.get("voice_profile") if isinstance(raw.get("voice_profile"), dict) else {}
    v_out = merged["voice_profile"]
    if isinstance(v_in.get("voice_name"), str) and v_in["voice_name"].strip():
        v_out["voice_name"] = v_in["voice_name"].strip()[:80]
    if v_in.get("speaking_rate") is not None:
        v_out["speaking_rate"] = round(max(0.90, min(1.12, float(v_in["speaking_rate"]))), 2)
    if v_in.get("pitch") is not None:
        v_out["pitch"] = round(max(-3.0, min(2.0, float(v_in["pitch"]))), 1)
    if isinstance(v_in.get("tone_keywords"), str) and v_in["tone_keywords"].strip():
        v_out["tone_keywords"] = v_in["tone_keywords"].strip()[:180]

    vs_in = raw.get("visual_style") if isinstance(raw.get("visual_style"), dict) else {}
    vs_out = merged["visual_style"]
    if isinstance(vs_in.get("visual_style_guide"), str) and vs_in["visual_style_guide"].strip():
        vs_out["visual_style_guide"] = vs_in["visual_style_guide"].strip()[:600]
    grade_key = str(vs_in.get("color_grade_key") or vs_out.get("color_grade_key") or "editorial_neutral")
    if grade_key in SAFE_COLOR_GRADES:
        vs_out["color_grade_key"] = grade_key
        vs_out["color_grade_ffmpeg"] = SAFE_COLOR_GRADES[grade_key]
    if isinstance(vs_in.get("progress_bar_hex"), str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", vs_in["progress_bar_hex"]):
        vs_out["progress_bar_hex"] = vs_in["progress_bar_hex"]
    if isinstance(vs_in.get("is_voxel"), bool):
        vs_out["is_voxel"] = vs_in["is_voxel"]
    if isinstance(vs_in.get("is_vox"), bool):
        vs_out["is_vox"] = vs_in["is_vox"]
    else:
        vs_out.setdefault("is_vox", merged.get("archetype") == "vox_editorial")

    a_in = raw.get("audio_and_sfx") if isinstance(raw.get("audio_and_sfx"), dict) else {}
    a_out = merged["audio_and_sfx"]
    if isinstance(a_in.get("music_mood_query"), str) and a_in["music_mood_query"].strip():
        a_out["music_mood_query"] = " ".join(a_in["music_mood_query"].strip().split()[:3])
    if a_in.get("sfx_palette") in VALID_SFX_PALETTES:
        a_out["sfx_palette"] = a_in["sfx_palette"]
    if a_in.get("music_volume") is not None:
        a_out["music_volume"] = round(max(0.18, min(0.42, float(a_in["music_volume"]))), 2)

    c_in = raw.get("caption_style") if isinstance(raw.get("caption_style"), dict) else {}
    c_out = merged["caption_style"]
    if isinstance(c_in.get("highlight_color_bgr"), str) and re.fullmatch(r"&H[0-9A-Fa-f]{8}&", c_in["highlight_color_bgr"]):
        c_out["highlight_color_bgr"] = c_in["highlight_color_bgr"]
    if c_in.get("words_per_beat") is not None:
        c_out["words_per_beat"] = int(max(2, min(5, int(c_in["words_per_beat"]))))
    if isinstance(c_in.get("uppercase"), bool):
        c_out["uppercase"] = c_in["uppercase"]

    return merged


class NicheBlueprintAnalyzer:
    """Researches a requested niche & video style online, then builds a reproducible editing, palette, voice & SFX blueprint."""

    def __init__(self, use_mock: bool = False, db: Any = None, owner_user_id: Any = None):
        self.use_mock = use_mock
        self.db = db
        self.owner_user_id = owner_user_id

    def analyze(
        self,
        niche: str,
        description: str = "",
        visual_style_hint: str = "",
        reference_style: str = "",
    ) -> dict[str, Any]:
        combined_hint = " ".join(x for x in (reference_style, visual_style_hint) if x and x.strip()).strip()
        bp = build_deterministic_blueprint(niche, description=description, visual_hint=combined_hint)
        effective_style = (reference_style or visual_style_hint or niche).strip()
        bp["reference_style"] = (reference_style or visual_style_hint or "").strip()

        from app.workers.style_researcher import VideoStyleResearcher

        research_bundle: dict[str, Any] = {"sources": [], "summary_text": ""}
        try:
            research_bundle = VideoStyleResearcher(use_mock=self.use_mock).research(
                style_query=effective_style,
                niche=niche,
                description=description,
            )
            bp["style_sources"] = research_bundle.get("sources") or []
        except Exception as exc:
            logger.info("Online video-style research skipped cleanly: %s", exc)

        if self.use_mock:
            if bp.get("style_sources"):
                bp["analysis_source"] = "mock_online_style_research"
            return _sanitize_blueprint(bp, fallback_niche=niche)

        try:
            cost_hooks = None
            if self.db is not None and self.owner_user_id is not None:
                from app.cost.hooks import ProviderCostHooks

                cost_hooks = ProviderCostHooks(
                    db=self.db,
                    owner_user_id=self.owner_user_id,
                    operation_type="text_generation",
                    expected_units=1.0,
                    scope="niche_blueprint",
                    record_ledger=True,
                )
            elif not self.use_mock:
                # Fail safe: never execute an unpreflighted live LLM call without DB cost context
                logger.info("Niche blueprint live LLM refinement skipped (no DB cost context provided).")
                return _sanitize_blueprint(bp, fallback_niche=niche)
            llm = get_llm_provider(use_mock=False, cost_hooks=cost_hooks)
            if llm.is_mock:
                return _sanitize_blueprint(bp, fallback_niche=niche)
            sources_ctx = research_bundle.get("summary_text") or "No external articles retrieved."
            prompt = (
                f"Research & replicate the exact video aesthetic, animation motion, pacing, color palette, typography, "
                f"and editing style requested by the creator.\n"
                f"Channel Niche: {niche}\n"
                f"Requested Reference Video / Editing Style: {effective_style}\n"
                f"Creator Vision: {description or 'Not provided'}\n"
                f"Baseline Archetype: {bp['archetype']} ({bp['detected_category']})\n\n"
                f"LIVE ONLINE STYLE RESEARCH FINDINGS:\n{sources_ctx}\n\n"
                f"Return JSON matching NicheRefinementOutput so our multi-layer SVG/motion-graphics animator & FFmpeg editor replicate this exact style:\n"
                f"- animation_preset MUST be one of {sorted(VALID_ANIMATION_PRESETS)}.\n"
                f"- cut_style MUST be one of {sorted(VALID_CUT_STYLES)}.\n"
                f"- sfx_palette MUST be one of {sorted(VALID_SFX_PALETTES)}.\n"
                f"- palette_bg_hex, palette_ink_hex, palette_accent_hex, palette_secondary_hex MUST be valid 6-digit hex colors (#RRGGBB) matching that researched style.\n"
                f"- visual_treatment_notes: concrete instructions telling our vector/motion artist EXACTLY how to illustrate & animate scenes like {effective_style}.\n"
                f"- Keep music_mood_query strictly 2 words suitable for Openverse search."
            )
            res = llm.generate(
                prompt=prompt,
                system_instruction=(
                    "You are a viral YouTube Shorts creative director who studies creator editing breakdowns online "
                    "and translates them into concrete multi-layer motion graphics, color palettes, cut rhythms, and sound design."
                ),
                response_schema=NicheRefinementOutput,
            )
            refined = res.parsed_json if isinstance(res.parsed_json, dict) else {}
            if isinstance(refined, dict) and refined:
                bp["detected_category"] = str(refined.get("detected_category") or bp["detected_category"])[:80]
                bp["style_summary"] = str(refined.get("style_summary") or bp["style_summary"])[:360]
                bp["target_audience"] = str(refined.get("target_audience") or bp["target_audience"])[:260]
                bp["editorial_direction"] = str(refined.get("editorial_direction") or bp["editorial_direction"])[:400]
                bp["hook_formula"] = str(refined.get("hook_formula") or bp["hook_formula"])[:240]
                bp["visual_style"]["visual_style_guide"] = str(
                    refined.get("visual_style_guide") or bp["visual_style"]["visual_style_guide"]
                )[:400]
                if isinstance(refined.get("visual_treatment_notes"), str) and refined["visual_treatment_notes"].strip():
                    bp["visual_treatment_notes"] = refined["visual_treatment_notes"].strip()[:450]
                if refined.get("animation_preset") in VALID_ANIMATION_PRESETS:
                    bp["animation_preset"] = refined["animation_preset"]
                pal = dict(bp.get("palette_colors") or {})
                for p_src, p_dst in (
                    ("palette_bg_hex", "bg"),
                    ("palette_ink_hex", "ink"),
                    ("palette_accent_hex", "accent"),
                    ("palette_secondary_hex", "secondary"),
                ):
                    hex_val = refined.get(p_src)
                    if isinstance(hex_val, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", hex_val):
                        pal[p_dst] = hex_val
                bp["palette_colors"] = pal
                if re.fullmatch(r"#[0-9A-Fa-f]{6}", str(pal.get("accent") or "")):
                    bp["visual_style"]["progress_bar_hex"] = pal["accent"]
                bp["voice_profile"]["tone_keywords"] = str(
                    refined.get("tone_keywords") or bp["voice_profile"]["tone_keywords"]
                )[:140]
                if refined.get("speaking_rate") is not None:
                    bp["voice_profile"]["speaking_rate"] = round(
                        max(0.92, min(1.10, float(refined["speaking_rate"]))), 2
                    )
                if refined.get("avg_scene_duration_sec") is not None:
                    bp["pacing_profile"]["avg_scene_duration_sec"] = round(
                        max(2.6, min(6.0, float(refined["avg_scene_duration_sec"]))), 2
                    )
                if refined.get("target_duration_sec") is not None:
                    bp["pacing_profile"]["target_duration_sec"] = int(
                        max(30, min(90, int(refined["target_duration_sec"])))
                    )
                if refined.get("cut_style") in VALID_CUT_STYLES:
                    bp["pacing_profile"]["cut_style"] = refined["cut_style"]
                if refined.get("sfx_palette") in VALID_SFX_PALETTES:
                    bp["audio_and_sfx"]["sfx_palette"] = refined["sfx_palette"]
                if isinstance(refined.get("music_mood_query"), str) and refined["music_mood_query"].strip():
                    bp["audio_and_sfx"]["music_mood_query"] = " ".join(
                        refined["music_mood_query"].strip().split()[:3]
                    )
                bp["analysis_source"] = "online_researched" if bp.get("style_sources") else "ai_refined"
        except Exception as exc:
            logger.info("Niche blueprint LLM refinement skipped, using researched/archetype engine: %s", exc)

        return _sanitize_blueprint(bp, fallback_niche=niche)


def get_channel_niche_blueprint(channel: Any | None) -> dict[str, Any]:
    """Read stored niche_blueprint from ChannelProfile.default_voice_profile, or derive deterministically."""
    if channel is None:
        return build_deterministic_blueprint("Modern Shorts")
    vp = getattr(channel, "default_voice_profile", None) or {}
    if isinstance(vp, dict) and isinstance(vp.get("niche_blueprint"), dict):
        return _sanitize_blueprint(vp["niche_blueprint"], fallback_niche=getattr(channel, "niche", "Modern Shorts"))
    return build_deterministic_blueprint(
        niche=getattr(channel, "niche", "Modern Shorts") or "Modern Shorts",
        description=getattr(channel, "editorial_direction", "") or "",
        visual_hint=getattr(channel, "visual_style_guide", "") or "",
    )


def apply_blueprint_to_channel(
    channel: Any,
    blueprint: dict[str, Any],
    *,
    preserve_explicit_voice: bool = False,
    overwrite_editorial: bool = True,
) -> dict[str, Any]:
    """Attach sanitized NicheBlueprint onto ChannelProfile and apply matching voice, pacing & visual defaults."""
    clean = _sanitize_blueprint(blueprint, fallback_niche=getattr(channel, "niche", "Modern Shorts"))
    existing_vp = dict(getattr(channel, "default_voice_profile", None) or {})
    if not preserve_explicit_voice:
        existing_vp["provider"] = clean["voice_profile"]["provider"]
        existing_vp["voice_name"] = clean["voice_profile"]["voice_name"]
        existing_vp["speaking_rate"] = clean["voice_profile"]["speaking_rate"]
        existing_vp["pitch"] = clean["voice_profile"]["pitch"]
    existing_vp["niche_blueprint"] = clean
    channel.default_voice_profile = existing_vp

    if overwrite_editorial:
        channel.brand_voice_tone = clean["voice_profile"]["tone_keywords"]
        channel.visual_style_guide = clean["visual_style"]["visual_style_guide"]
        if not (channel.target_audience or "").strip():
            channel.target_audience = clean["target_audience"]
        if not (channel.editorial_direction or "").strip():
            channel.editorial_direction = clean["editorial_direction"]
        channel.default_duration_target_sec = int(clean["pacing_profile"]["target_duration_sec"])
    return clean
