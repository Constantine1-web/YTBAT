"""100% Original Zero-Stock AI Visuals & Multi-Layer Motion Video Engine (SVG/FLUX -> Animated 1080x1920 MP4)."""

from __future__ import annotations

import base64
import copy
from dataclasses import dataclass
import hashlib
import html
import logging
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import httpx

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

SVG_NS = "http://www.w3.org/2000/svg"
FORBIDDEN_SVG_TAGS = {"script", "foreignobject", "image", "iframe", "embed", "object", "link", "a"}
SHAPE_TAGS = {"path", "circle", "ellipse", "rect", "polygon", "polyline", "line"}
ALLOWED_SVG_ROOT_URL_ATTRS = {"xmlns", "xmlns:xlink"}

DIAGRAM_VISUAL_TYPES = {"data_viz", "animated_map", "motion_graphic"}

ANIMATED_SVG_DIRECTOR_SYSTEM = """You are a senior motion-graphics director for YouTube Shorts.
Design a crisp 1080x1920 vertical SVG scene organized into 3 ANIMATED PARALLAX LAYERS so our compositor can turn it into an animated 30 FPS video clip matching the exact spoken line and target creator style.

HARD RULES:
1. Output ONLY raw valid XML starting with <svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920"> and ending with </svg>. No markdown fences or prose.
2. NEVER use <script>, <image>, <foreignObject>, <iframe>, external URLs, or event handler attributes.
3. MANDATORY 3-LAYER STRUCTURE inside <svg> (in this exact order after <defs>):
   - <g id="layer-bg"> : Full-canvas backdrop rect + subtle grid lines / environmental atmosphere using the EXACT locked theme backdrop color given in the prompt (do NOT flip light/dark between scenes).
   - <g id="layer-subject"> : Primary hero artwork (vehicles, buildings, maps, devices, silhouettes, bar charts, cutaways) centered inside SAFE ZONE x=110..970, y=400..1380.
   - <g id="layer-callout"> : Foreground overlays (accent arrows, highlight circles, connecting dotted lines, minimal 1-3 word callouts/numbers in font-family="Liberation Sans, DejaVu Sans, sans-serif"). Keeps top y=0..360 and bottom y=1440..1920 completely clear!
4. VISUAL & FACTUAL CRAFT:
   - Define 2-4 crisp <linearGradient> / <radialGradient> fills in <defs> for depth.
   - Draw 22 to 48 concrete layered vector shapes depicting the ACTUAL subject and action in the narration line, honoring the requested creator style and color palette!
   - Use organic rounded ellipses/bezier paths for natural objects (algae, barnacles, clouds, terrain) — never crude blocky domino squares or stick shapes.
   - NEVER invent unverified statistics, percentages, dollar figures, or fake numeric chart ticks (like "-40%", "+140%", "$10M") unless that EXACT number appears in the spoken narration or direction. Use clean qualitative labels (e.g. "LOW DRAG", "HIGH DRAG") when no sourced number is provided.
   - Keep ALL text labels strictly inside x=110..970 with >=24px edge padding so nothing clips (no "ATERLINE" cutoffs), and NEVER draw horizontal divider lines, underlines, or accent rules through text labels or pill badges.
   - Never leave a blank empty center or use long paragraphs inside SVG text.
"""


def _is_dark_hex(color: str) -> bool:
    h = (color or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return (0.299 * r + 0.587 * g + 0.114 * b) < 128.0
        except ValueError:
            pass
    return False


def resolve_locked_palette_theme(
    palette_colors: dict[str, str] | None = None,
    style_notes: str = "",
    reference_style: str = "",
) -> tuple[str, str, str, str, str]:
    """Return a single cohesive (theme_mode, bg_hex, ink_hex, accent_hex, sec_hex) locked across every scene."""
    pal = palette_colors or {}
    cue = f"{style_notes} {reference_style}".lower()
    raw_bg = str(pal.get("bg") or "").strip()
    raw_ink = str(pal.get("ink") or "").strip()
    raw_bg_alt = str(pal.get("bg_alt") or "").strip()
    raw_ink_alt = str(pal.get("ink_alt") or "").strip()

    # Keep a consistent single theme per video instead of flip-flopping dark/light every odd/even scene.
    wants_light = any(k in cue for k in ("newsprint", "warm paper", "off-white", "paper collage", "bright pastel"))
    wants_dark = any(k in cue for k in ("dark", "noir", "investigative", "night", "cosmic", "space", "cyber"))

    if wants_light and not wants_dark:
        bg_hex = raw_bg if (raw_bg and not _is_dark_hex(raw_bg)) else (raw_bg_alt if (raw_bg_alt and not _is_dark_hex(raw_bg_alt)) else "#EFECE4")
        ink_hex = raw_ink if (raw_ink and _is_dark_hex(raw_ink)) else "#18181B"
        theme = "light"
    elif wants_dark or (raw_bg and _is_dark_hex(raw_bg)):
        bg_hex = raw_bg if (raw_bg and _is_dark_hex(raw_bg)) else (raw_bg_alt if (raw_bg_alt and _is_dark_hex(raw_bg_alt)) else "#13161E")
        ink_hex = raw_ink if (raw_ink and not _is_dark_hex(raw_ink)) else (raw_ink_alt if (raw_ink_alt and not _is_dark_hex(raw_ink_alt)) else "#F3F1F8")
        theme = "dark"
    elif raw_bg:
        bg_hex = raw_bg
        theme = "dark" if _is_dark_hex(bg_hex) else "light"
        ink_hex = raw_ink or ("#F3F1F8" if theme == "dark" else "#18181B")
    else:
        theme = "dark"
        bg_hex = "#13161E"
        ink_hex = "#F3F1F8"

    accent_hex = str(pal.get("accent") or "#FACC15")
    sec_hex = str(pal.get("secondary") or ("#38BDF8" if theme == "dark" else "#2563EB"))
    return theme, bg_hex, ink_hex, accent_hex, sec_hex


@dataclass(frozen=True)
class OriginalVisualResult:
    """Generated original animated MP4 video (or high-res still) tailored to a scene."""

    media_bytes: bytes
    asset_type: str  # "scene_video" when animated to MP4, else "scene_image"
    mime_type: str
    ext: str
    width: int
    height: int
    provider: str
    model: str
    source_type: str  # "ai_generated" or "channel_owned"
    licensor_name: str
    license_name: str
    duration_sec: float = 4.5
    attribution_required: bool = False
    attribution_text: str | None = None
    svg_source: str | None = None
    preview_image_bytes: bytes | None = None


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _extract_svg_block(raw_text: str) -> str:
    text = (raw_text or "").strip()
    text = re.sub(r"^```(?:svg|xml|html)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    m = re.search(r"<svg\b[\s\S]*?</svg>", text, flags=re.IGNORECASE)
    if not m:
        raise ValueError("No <svg>...</svg> element found in model output.")
    return m.group(0).strip()


def sanitize_and_validate_svg(
    raw_text: str,
    min_shapes: int = 6,
    width: int = 1080,
    height: int = 1920,
) -> tuple[str, int]:
    """Extract, sanitize dangerous/external constructs, enforce target viewBox, and count vector shapes."""
    svg_str = _extract_svg_block(raw_text)
    svg_str = re.sub(r"<!DOCTYPE[^>]*>", "", svg_str, flags=re.IGNORECASE)
    if "<!ENTITY" in svg_str.upper():
        raise ValueError("XML ENTITY declarations are disallowed.")

    ET.register_namespace("", SVG_NS)
    try:
        root = ET.fromstring(svg_str)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed SVG XML: {exc}") from exc

    if _local_tag(root.tag) != "svg":
        raise ValueError(f"Expected <svg> root element, got <{root.tag}>.")

    def _clean_node(node: ET.Element) -> None:
        to_remove: list[ET.Element] = []
        for child in list(node):
            tag_name = _local_tag(child.tag)
            if tag_name in FORBIDDEN_SVG_TAGS:
                to_remove.append(child)
                continue
            _clean_node(child)
        for bad in to_remove:
            node.remove(bad)

        for attr_name in list(node.attrib.keys()):
            low_name = attr_name.lower()
            val = (node.attrib.get(attr_name) or "").strip()
            low_val = val.lower()
            if low_name.startswith("on"):
                del node.attrib[attr_name]
                continue
            if low_name in {"href", "xlink:href"} and not val.startswith("#"):
                del node.attrib[attr_name]
                continue
            if "javascript:" in low_val or "data:text/html" in low_val:
                del node.attrib[attr_name]
                continue
            if (
                node is not root or low_name not in ALLOWED_SVG_ROOT_URL_ATTRS
            ) and ("http://" in low_val or "https://" in low_val):
                if "w3.org/2000/svg" not in low_val and "w3.org/1999/xlink" not in low_val:
                    del node.attrib[attr_name]

    _clean_node(root)

    # Do NOT duplicate xmlns attribute when ElementTree already emits it via tag namespace
    root.attrib.pop("xmlns", None)
    if "}" not in root.tag:
        root.attrib["xmlns"] = SVG_NS
    root.attrib["width"] = str(int(width))
    root.attrib["height"] = str(int(height))
    if not root.attrib.get("viewBox"):
        root.attrib["viewBox"] = f"0 0 {int(width)} {int(height)}"

    shape_count = sum(1 for el in root.iter() if _local_tag(el.tag) in SHAPE_TAGS)
    if shape_count < min_shapes:
        raise ValueError(f"SVG too sparse ({shape_count} shapes < {min_shapes} minimum).")

    clean_xml = ET.tostring(root, encoding="unicode")
    if not clean_xml.startswith("<?xml"):
        clean_xml = f'<?xml version="1.0" encoding="UTF-8"?>\n{clean_xml}'
    return clean_xml, shape_count


def split_svg_into_three_layers(
    svg_xml: str,
    fallback_bg: str = "#13161E",
    width: int = 1080,
    height: int = 1920,
) -> tuple[str, str, str]:
    """Split a validated SVG into (background_svg, subject_svg_transparent, overlay_svg_transparent)."""
    ET.register_namespace("", SVG_NS)
    root = ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", svg_xml).strip())
    w_s, h_s = str(int(width)), str(int(height))

    defs_elems = [copy.deepcopy(c) for c in list(root) if _local_tag(c.tag) in {"defs", "style"}]

    def _wrap_layer(children: list[ET.Element], add_fallback_bg: bool = False) -> str:
        layer_root = ET.Element(f"{{{SVG_NS}}}svg" if "}" in root.tag else "svg")
        if "}" not in root.tag:
            layer_root.attrib["xmlns"] = SVG_NS
        layer_root.attrib["width"] = w_s
        layer_root.attrib["height"] = h_s
        layer_root.attrib["viewBox"] = root.attrib.get("viewBox", f"0 0 {w_s} {h_s}")
        for d in defs_elems:
            layer_root.append(copy.deepcopy(d))
        if add_fallback_bg:
            bg_rect = ET.Element("rect", {"width": w_s, "height": h_s, "fill": fallback_bg})
            layer_root.append(bg_rect)
        for ch in children:
            layer_root.append(copy.deepcopy(ch))
        xml_str = ET.tostring(layer_root, encoding="unicode")
        return f'<?xml version="1.0" encoding="UTF-8"?>\n{xml_str}'

    non_defs = [c for c in list(root) if _local_tag(c.tag) not in {"defs", "style"}]
    by_id = {str(c.attrib.get("id") or "").lower(): c for c in non_defs if _local_tag(c.tag) == "g"}

    bg_group = next((by_id[k] for k in ("layer-bg", "background") if k in by_id), None)
    subj_group = next((by_id[k] for k in ("layer-subject", "subject") if k in by_id), None)
    call_group = next((by_id[k] for k in ("layer-callout", "layer-overlay", "callout") if k in by_id), None)

    if bg_group is not None and subj_group is not None:
        bg_nodes = [bg_group]
        subj_nodes = [subj_group]
        call_nodes = [call_group] if call_group is not None else []
        for c in non_defs:
            if c not in (bg_group, subj_group, call_group):
                subj_nodes.append(c)
        return (
            _wrap_layer(bg_nodes, add_fallback_bg=len(list(bg_group)) == 0),
            _wrap_layer(subj_nodes, add_fallback_bg=False),
            _wrap_layer(call_nodes, add_fallback_bg=False),
        )

    # Heuristic 3-way split when LLM omitted explicit layer IDs
    bg_nodes: list[ET.Element] = []
    subj_nodes: list[ET.Element] = []
    call_nodes: list[ET.Element] = []

    for idx, c in enumerate(non_defs):
        tag = _local_tag(c.tag)
        w_str = str(c.attrib.get("width") or "")
        h_str = str(c.attrib.get("height") or "")
        is_full_bg = tag == "rect" and (w_str in {"1080", "100%"} or h_str in {"1920", "100%"})
        is_grid_line = tag == "line" and idx < max(4, len(non_defs) // 3)
        if is_full_bg or is_grid_line:
            bg_nodes.append(c)
        elif tag in {"text", "polyline"} or idx >= max(2, int(len(non_defs) * 0.72)):
            call_nodes.append(c)
        else:
            subj_nodes.append(c)

    if not subj_nodes and call_nodes:
        subj_nodes, call_nodes = call_nodes[: max(1, len(call_nodes) // 2)], call_nodes[max(1, len(call_nodes) // 2) :]
    elif not subj_nodes and len(bg_nodes) > 1:
        subj_nodes = bg_nodes[1:]
        bg_nodes = bg_nodes[:1]

    return (
        _wrap_layer(bg_nodes, add_fallback_bg=len(bg_nodes) == 0),
        _wrap_layer(subj_nodes, add_fallback_bg=False),
        _wrap_layer(call_nodes, add_fallback_bg=False),
    )


def rasterize_svg_to_png(
    svg_xml: str,
    ffmpeg_bin: str = "ffmpeg",
    width: int = 1080,
    height: int = 1920,
    rgba: bool = False,
) -> bytes:
    """Rasterize validated SVG XML into a sharp 1080x1920 PNG (opaque or RGBA transparent) via FFmpeg librsvg."""
    if shutil.which(ffmpeg_bin) is None:
        raise RuntimeError(f"{ffmpeg_bin} binary not found for SVG rasterization.")

    with tempfile.TemporaryDirectory(prefix="ytbat_svg_") as tmp_dir:
        svg_path = Path(tmp_dir) / "scene.svg"
        png_path = Path(tmp_dir) / "scene.png"
        svg_path.write_text(svg_xml, encoding="utf-8")

        vf = f"scale={width}:{height}"
        cmd = [ffmpeg_bin, "-y", "-i", str(svg_path), "-vf", vf]
        if rgba:
            cmd.extend(["-pix_fmt", "rgba"])
        cmd.extend(["-frames:v", "1", str(png_path)])

        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if res.returncode != 0 or not png_path.exists():
            raise RuntimeError(f"FFmpeg SVG rasterization failed (rc={res.returncode}): {res.stderr[-300:]}")
        raw = png_path.read_bytes()
        if len(raw) < 1024 or not raw.startswith(b"\x89PNG"):
            raise RuntimeError(f"Rasterized PNG invalid or too small ({len(raw)} bytes).")
        return raw


def _motion_filter_for_preset(
    animation_preset: str,
    total_frames: int,
    dur: float,
    accent_hex: str,
    width: int = 1080,
    height: int = 1920,
) -> str:
    """Return FFmpeg 3-layer [0:v]=bg, [1:v]=fg(rgba), [2:v]=callout(rgba) parallax compositor filtergraph."""
    frames = max(36, int(total_frames))
    denom = max(1, frames - 1)
    safe_accent = accent_hex if re.fullmatch(r"#[0-9A-Fa-f]{6}", accent_hex or "") else "#FACC15"

    if animation_preset == "kinetic_whip":
        bg_z = f"1.0+0.04*on/{denom}"
        fg_z = f"1.0+0.12*on/{denom}"
        fg_x = f"max(0,95*(1-min(1,t/0.24)))"
        fg_y = "0"
        fg_fade = "0.22"
        ann_st = "0.32"
        ann_d = "0.24"
    elif animation_preset == "noir_slow_push":
        bg_z = f"1.0+0.05*on/{denom}"
        fg_z = f"1.02+0.09*on/{denom}"
        fg_x = "0"
        fg_y = f"max(0,22*(1-min(1,t/0.50)))"
        fg_fade = "0.45"
        ann_st = "0.60"
        ann_d = "0.40"
    elif animation_preset == "cosmic_parallax":
        bg_z = f"1.08-0.07*on/{denom}"
        fg_z = f"1.0+0.10*on/{denom}"
        fg_x = "0"
        fg_y = f"max(0,30*(1-min(1,t/0.40)))"
        fg_fade = "0.32"
        ann_st = "0.48"
        ann_d = "0.32"
    elif animation_preset == "bold_vector_pop":
        bg_z = f"1.0+0.05*on/{denom}"
        fg_z = f"1.08-0.06*min(1,on/15)+0.06*on/{denom}"
        fg_x = "0"
        fg_y = f"max(0,44*(1-min(1,t/0.28)))"
        fg_fade = "0.22"
        ann_st = "0.40"
        ann_d = "0.28"
    else:  # editorial_cutout (Vox investigative style)
        bg_z = f"1.0+0.045*on/{denom}"
        fg_z = f"1.01+0.085*on/{denom}"
        fg_x = "0"
        fg_y = f"max(0,38*(1-min(1,t/0.34)))"
        fg_fade = "0.28"
        ann_st = "0.50"
        ann_d = "0.32"

    ow_bg = max(width + 2, int(round(width * 1.067)) // 2 * 2)
    oh_bg = max(height + 2, int(round(height * 1.067)) // 2 * 2)
    ow_fg = max(width + 4, int(round(width * 1.08)) // 2 * 2)
    oh_fg = max(height + 4, int(round(height * 1.08)) // 2 * 2)
    bar_x = 160 if width > height else 90
    bar_w = (width - 320) if width > height else 900
    bar_y = (height - 118) if width > height else 1452
    return (
        f"[0:v]scale={ow_bg}:{oh_bg},zoompan=z='{bg_z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps=30,format=rgba[bg];"
        f"[1:v]scale={ow_fg}:{oh_fg},zoompan=z='{fg_z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps=30,format=rgba,fade=t=in:st=0.04:d={fg_fade}:alpha=1[fg];"
        f"[bg][fg]overlay=x='{fg_x}':y='{fg_y}':format=auto[base];"
        f"[2:v]loop=loop={frames + 6}:size=1:start=0,fps=30,trim=duration={dur:.3f},setpts=PTS-STARTPTS,format=rgba,fade=t=in:st={ann_st}:d={ann_d}:alpha=1[ann];"
        f"[base][ann]overlay=x='max(0,44*(1-min(1,max(0,(t-{ann_st})/{ann_d}))))':y=0:format=auto,"
        f"drawbox=x={bar_x}:y={bar_y}:w='min({bar_w},max(16,{bar_w}*min(1,t/{max(1.0, dur * 0.85):.2f})))':h=6:color={safe_accent}@0.88:t=fill,"
        f"format=yuv420p[vout]"
    )


def render_three_layer_motion_mp4(
    *,
    svg_xml: str,
    duration_sec: float,
    animation_preset: str = "editorial_cutout",
    accent_hex: str = "#FACC15",
    fallback_bg: str = "#13161E",
    ffmpeg_bin: str = "ffmpeg",
    width: int = 1080,
    height: int = 1920,
) -> tuple[bytes, bytes]:
    """Compile a 3-layer SVG into a 30fps H.264 animated MP4 plus a mid-scene PNG preview frame."""
    if shutil.which(ffmpeg_bin) is None:
        raise RuntimeError(f"{ffmpeg_bin} binary not found for motion MP4 rendering.")

    dur = max(2.2, min(45.0, float(duration_sec or 4.5)))
    frames = max(66, int(round(dur * 30)))
    bg_svg, fg_svg, ann_svg = split_svg_into_three_layers(
        svg_xml, fallback_bg=fallback_bg, width=width, height=height
    )

    bg_png = rasterize_svg_to_png(bg_svg, ffmpeg_bin=ffmpeg_bin, width=width, height=height, rgba=True)
    fg_png = rasterize_svg_to_png(fg_svg, ffmpeg_bin=ffmpeg_bin, width=width, height=height, rgba=True)
    ann_png = rasterize_svg_to_png(ann_svg, ffmpeg_bin=ffmpeg_bin, width=width, height=height, rgba=True)

    with tempfile.TemporaryDirectory(prefix="ytbat_anim_") as tmp_dir:
        tmp = Path(tmp_dir)
        (tmp / "bg.png").write_bytes(bg_png)
        (tmp / "fg.png").write_bytes(fg_png)
        (tmp / "ann.png").write_bytes(ann_png)
        mp4_path = tmp / "scene_anim.mp4"
        preview_path = tmp / "scene_preview.png"

        fc = _motion_filter_for_preset(animation_preset, frames, dur, accent_hex, width=width, height=height)
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(tmp / "bg.png"),
            "-i",
            str(tmp / "fg.png"),
            "-i",
            str(tmp / "ann.png"),
            "-filter_complex",
            fc,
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
            str(mp4_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not mp4_path.exists():
            raise RuntimeError(f"FFmpeg 3-layer animation failed (rc={res.returncode}): {res.stderr[-300:]}")

        # Extract mid-scene composite frame (once foreground + annotations have entered) for Vision alignment & thumbs
        mid_ts = min(max(0.8, dur * 0.55), max(0.8, dur - 0.25))
        subprocess.run(
            [ffmpeg_bin, "-y", "-ss", f"{mid_ts:.2f}", "-i", str(mp4_path), "-frames:v", "1", str(preview_path)],
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        )
        return mp4_path.read_bytes(), preview_path.read_bytes()


def animate_raster_to_motion_mp4(
    *,
    image_bytes: bytes,
    ext: str,
    narration_segment: str,
    headline: str = "",
    duration_sec: float = 4.5,
    animation_preset: str = "editorial_cutout",
    accent_hex: str = "#FACC15",
    ffmpeg_bin: str = "ffmpeg",
    width: int = 1080,
    height: int = 1920,
) -> bytes:
    """Turn any original raster AI image (Cloudflare FLUX / HF) into an animated 30fps MP4 clip."""
    if shutil.which(ffmpeg_bin) is None:
        raise RuntimeError(f"{ffmpeg_bin} binary not found.")

    dur = max(2.2, min(45.0, float(duration_sec or 4.5)))
    frames = max(66, int(round(dur * 30)))
    denom = max(1, frames - 1)
    safe_accent = accent_hex if re.fullmatch(r"#[0-9A-Fa-f]{6}", accent_hex or "") else "#FACC15"
    ow = max(width + 4, int(round(width * 1.08)) // 2 * 2)
    oh = max(height + 4, int(round(height * 1.08)) // 2 * 2)
    is_wide = width > height

    # Build a crisp transparent SVG callout/frame overlay keyed to this scene's narration
    tag = _short_label(headline or narration_segment, max_words=3, max_chars=24)
    if is_wide:
        overlay_svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="{SVG_NS}" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <rect x="84" y="64" width="{width - 168}" height="{height - 180}" rx="18" fill="none" stroke="{safe_accent}" stroke-width="5" stroke-opacity="0.72"/>
  <rect x="120" y="{height - 200}" width="380" height="52" rx="8" fill="{safe_accent}"/>
  <text x="310" y="{height - 166}" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="24" font-weight="700" fill="#111111">{tag}</text>
</svg>"""
    else:
        overlay_svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="{SVG_NS}" width="1080" height="1920" viewBox="0 0 1080 1920">
  <rect x="76" y="396" width="928" height="1010" rx="18" fill="none" stroke="{safe_accent}" stroke-width="5" stroke-opacity="0.72"/>
  <rect x="110" y="1325" width="380" height="52" rx="8" fill="{safe_accent}"/>
  <text x="300" y="1359" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="24" font-weight="700" fill="#111111">{tag}</text>
</svg>"""
    ov_png = rasterize_svg_to_png(overlay_svg, ffmpeg_bin=ffmpeg_bin, width=width, height=height, rgba=True)

    with tempfile.TemporaryDirectory(prefix="ytbat_rast_") as tmp_dir:
        tmp = Path(tmp_dir)
        img_file = tmp / f"src.{ext or 'png'}"
        img_file.write_bytes(image_bytes)
        (tmp / "ov.png").write_bytes(ov_png)
        mp4_path = tmp / "raster_motion.mp4"

        if animation_preset == "kinetic_whip":
            zp = f"z='1.02+0.12*on/{denom}':x='min(max((iw-iw/zoom)*on/{denom},0),iw-iw/zoom)':y='ih/2-(ih/zoom/2)'"
        elif animation_preset == "cosmic_parallax":
            zp = f"z='max(1.14-0.12*on/{denom},1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        else:
            zp = f"z='min(1.0+0.11*on/{denom},1.11)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"

        bar_x = 160 if is_wide else 90
        bar_w = (width - 320) if is_wide else 900
        bar_y = (height - 118) if is_wide else 1452
        fc = (
            f"[0:v]scale={ow}:{oh}:force_original_aspect_ratio=increase,crop={ow}:{oh},"
            f"zoompan={zp}:d={frames}:s={width}x{height}:fps=30,format=rgba[bg];"
            f"[1:v]loop=loop={frames + 6}:size=1:start=0,fps=30,trim=duration={dur:.3f},setpts=PTS-STARTPTS,format=rgba,fade=t=in:st=0.35:d=0.30:alpha=1[ov];"
            f"[bg][ov]overlay=0:0:format=auto,"
            f"drawbox=x={bar_x}:y={bar_y}:w='min({bar_w},max(16,{bar_w}*min(1,t/{max(1.0, dur * 0.85):.2f})))':h=6:color={safe_accent}@0.88:t=fill,"
            f"format=yuv420p[vout]"
        )
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(img_file),
                "-i",
                str(tmp / "ov.png"),
                "-filter_complex",
                fc,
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
                str(mp4_path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        return mp4_path.read_bytes()


def _short_label(text: str, max_words: int = 3, max_chars: int = 20) -> str:
    words = re.findall(r"[A-Za-z0-9$%.-]+", text or "")
    label = " ".join(words[:max_words]).upper()
    if len(label) > max_chars:
        label = label[: max_chars - 1].rstrip() + "…"
    return html.escape(label or "EVIDENCE")


def build_procedural_vox_svg(
    *,
    visual_type: str,
    scene_index: int,
    narration_segment: str,
    headline: str = "",
    topic: str = "",
    seed_offset: int = 0,
    palette_colors: dict[str, str] | None = None,
) -> str:
    """Deterministic 3-layer 1080x1920 editorial SVG vector graphic using a single locked video palette."""
    pal = palette_colors or {}
    theme, bg, ink, accent, secondary = resolve_locked_palette_theme(pal)
    bg_is_dark = theme == "dark"

    card = "#1B1F2B" if bg_is_dark else "#FFFFFF"
    muted = "#94A3B8" if bg_is_dark else "#64748B"
    grid = "#FFFFFF" if bg_is_dark else "#18181B"
    tertiary = "#F87171" if bg_is_dark else "#DC2626"
    shadow_op = "0.42" if bg_is_dark else "0.14"

    digest = hashlib.sha256(f"{topic}:{narration_segment}:{scene_index}:{seed_offset}".encode()).digest()
    grid_lines = []
    for gx in range(0, 1081, 64):
        grid_lines.append(
            f'<line x1="{gx}" y1="0" x2="{gx}" y2="1920" stroke="{grid}" stroke-opacity="0.06" stroke-width="1"/>'
        )
    for gy in range(0, 1921, 64):
        grid_lines.append(
            f'<line x1="0" y1="{gy}" x2="1080" y2="{gy}" stroke="{grid}" stroke-opacity="0.06" stroke-width="1"/>'
        )

    short_head = _short_label(headline or narration_segment, max_words=3, max_chars=22)
    scene_tag = f"SCENE {scene_index + 1:02d}"
    key_words = [w.upper() for w in re.findall(r"[A-Za-z0-9$%]{3,}", narration_segment or topic)][:5]
    w1 = html.escape((key_words[0] if len(key_words) > 0 else "PHASE 1")[:10])
    w2 = html.escape((key_words[1] if len(key_words) > 1 else "DATA")[:10])
    w3 = html.escape((key_words[2] if len(key_words) > 2 else "SIGNAL")[:10])

    vt = (visual_type or "").lower()
    if vt == "data_viz" or (vt not in {"animated_map", "motion_graphic"} and scene_index % 4 == 1):
        bars = []
        ann_items = []
        heights = [190 + (digest[i] % 240) for i in range(5)]
        peak_i = heights.index(max(heights))
        for i, h in enumerate(heights):
            bx = 165 + i * 155
            by = 1230 - h
            fill = accent if i == peak_i else (secondary if i % 2 == 0 else muted)
            lbl = html.escape((key_words[i] if i < len(key_words) else f"PT {i+1}")[:7])
            bars.append(f'<rect x="{bx}" y="{by}" width="110" height="{h}" rx="6" fill="{fill}"/>')
            ann_items.append(
                f'<text x="{bx + 55}" y="1282" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" '
                f'font-size="22" font-weight="700" fill="{muted}">{lbl}</text>'
            )
            ann_items.append(
                f'<text x="{bx + 55}" y="{by - 18}" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" '
                f'font-size="24" font-weight="700" fill="{ink}">{18 + (digest[i] % 82)}%</text>'
            )
        pts = " ".join(f"{220 + i * 155},{1230 - h - 62}" for i, h in enumerate(heights))
        subject_body = f"""
        <rect x="114" y="454" width="880" height="920" rx="18" fill="#000000" fill-opacity="{shadow_op}"/>
        <rect x="100" y="440" width="880" height="920" rx="18" fill="{card}" stroke="{ink}" stroke-width="5"/>
        <rect x="100" y="440" width="880" height="16" fill="{accent}"/>
        <line x1="150" y1="680" x2="930" y2="680" stroke="{ink}" stroke-opacity="0.12" stroke-width="2" stroke-dasharray="10,8"/>
        <line x1="150" y1="860" x2="930" y2="860" stroke="{ink}" stroke-opacity="0.12" stroke-width="2" stroke-dasharray="10,8"/>
        <line x1="150" y1="1040" x2="930" y2="1040" stroke="{ink}" stroke-opacity="0.12" stroke-width="2" stroke-dasharray="10,8"/>
        <line x1="145" y1="1230" x2="935" y2="1230" stroke="{ink}" stroke-width="5"/>
        {''.join(bars)}
        """
        callout_body = f"""
        <text x="150" y="530" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="26" font-weight="700" fill="{muted}">{scene_tag} · COMPARATIVE DATA</text>
        <text x="150" y="592" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="44" font-weight="700" fill="{ink}">{short_head}</text>
        {''.join(ann_items)}
        <polyline points="{pts}" fill="none" stroke="{tertiary}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
        {''.join(f'<circle cx="{220 + i * 155}" cy="{1230 - h - 62}" r="11" fill="{card}" stroke="{tertiary}" stroke-width="5"/>' for i, h in enumerate(heights))}
        """
    elif vt == "animated_map" or (vt not in {"motion_graphic"} and scene_index % 4 == 2):
        px1, py1 = 260 + (digest[0] % 80), 820 + (digest[1] % 90)
        px2, py2 = 720 + (digest[2] % 90), 700 + (digest[3] % 110)
        px3, py3 = 520 + (digest[4] % 90), 1090 + (digest[5] % 70)
        subject_body = f"""
        <rect x="114" y="454" width="880" height="920" rx="18" fill="#000000" fill-opacity="{shadow_op}"/>
        <rect x="100" y="440" width="880" height="920" rx="18" fill="{card}" stroke="{ink}" stroke-width="5"/>
        <rect x="130" y="560" width="820" height="740" rx="12" fill="url(#voxSea)"/>
        <line x1="130" y1="740" x2="950" y2="740" stroke="{ink}" stroke-opacity="0.14" stroke-width="2" stroke-dasharray="8,8"/>
        <line x1="130" y1="930" x2="950" y2="930" stroke="{ink}" stroke-opacity="0.14" stroke-width="2" stroke-dasharray="8,8"/>
        <line x1="130" y1="1120" x2="950" y2="1120" stroke="{ink}" stroke-opacity="0.14" stroke-width="2" stroke-dasharray="8,8"/>
        <line x1="340" y1="560" x2="340" y2="1300" stroke="{ink}" stroke-opacity="0.14" stroke-width="2" stroke-dasharray="8,8"/>
        <line x1="560" y1="560" x2="560" y2="1300" stroke="{ink}" stroke-opacity="0.14" stroke-width="2" stroke-dasharray="8,8"/>
        <line x1="780" y1="560" x2="780" y2="1300" stroke="{ink}" stroke-opacity="0.14" stroke-width="2" stroke-dasharray="8,8"/>
        <path d="M130,680 Q290,620 420,760 T360,1040 Q240,1130 130,1080 Z" fill="{secondary}" fill-opacity="0.28" stroke="{secondary}" stroke-width="4"/>
        <path d="M580,580 Q760,570 910,700 T890,990 Q710,1020 620,860 Z" fill="{secondary}" fill-opacity="0.28" stroke="{secondary}" stroke-width="4"/>
        <path d="M350,1110 Q520,1000 710,1140 T610,1290 Q410,1310 350,1110 Z" fill="{ink}" fill-opacity="0.14" stroke="{ink}" stroke-opacity="0.45" stroke-width="3"/>
        """
        callout_body = f"""
        <path d="M{px1},{py1} Q490,610 {px2},{py2}" fill="none" stroke="{accent}" stroke-width="9" stroke-dasharray="18,12" stroke-linecap="round"/>
        <path d="M{px2},{py2} Q690,980 {px3},{py3}" fill="none" stroke="{tertiary}" stroke-width="7" stroke-dasharray="12,10" stroke-linecap="round"/>
        <circle cx="{px1}" cy="{py1}" r="30" fill="{accent}" fill-opacity="0.28"/>
        <circle cx="{px1}" cy="{py1}" r="15" fill="{accent}" stroke="{ink}" stroke-width="5"/>
        <circle cx="{px2}" cy="{py2}" r="30" fill="{tertiary}" fill-opacity="0.28"/>
        <circle cx="{px2}" cy="{py2}" r="15" fill="{tertiary}" stroke="{ink}" stroke-width="5"/>
        <circle cx="{px3}" cy="{py3}" r="26" fill="{secondary}" fill-opacity="0.30"/>
        <circle cx="{px3}" cy="{py3}" r="13" fill="{secondary}" stroke="{ink}" stroke-width="5"/>
        <text x="150" y="518" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="30" font-weight="700" fill="{ink}">{scene_tag} · {short_head}</text>
        <rect x="{px1 - 65}" y="{py1 + 26}" width="130" height="38" rx="6" fill="{ink}"/>
        <text x="{px1}" y="{py1 + 53}" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="19" font-weight="700" fill="{bg}">{w1}</text>
        <rect x="{px2 - 65}" y="{py2 - 64}" width="130" height="38" rx="6" fill="{accent}"/>
        <text x="{px2}" y="{py2 - 37}" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="19" font-weight="700" fill="#111111">{w2}</text>
        """
    elif vt == "motion_graphic" or scene_index % 4 == 3:
        subject_body = f"""
        <rect x="114" y="454" width="880" height="920" rx="18" fill="#000000" fill-opacity="{shadow_op}"/>
        <rect x="100" y="440" width="880" height="920" rx="18" fill="{card}" stroke="{ink}" stroke-width="5"/>
        <rect x="100" y="440" width="880" height="16" fill="{secondary}"/>
        <rect x="170" y="610" width="740" height="150" rx="14" fill="{bg}" stroke="{ink}" stroke-width="4"/>
        <rect x="170" y="610" width="120" height="150" rx="14" fill="{secondary}"/>
        <rect x="170" y="868" width="740" height="150" rx="14" fill="{bg}" stroke="{ink}" stroke-width="4"/>
        <rect x="170" y="868" width="120" height="150" rx="14" fill="{accent}"/>
        <rect x="170" y="1126" width="740" height="150" rx="14" fill="{bg}" stroke="{ink}" stroke-width="4"/>
        <rect x="170" y="1126" width="120" height="150" rx="14" fill="{tertiary}"/>
        """
        callout_body = f"""
        <text x="540" y="535" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="34" font-weight="700" fill="{ink}">{short_head}</text>
        <text x="230" y="702" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="48" font-weight="700" fill="#FFFFFF">01</text>
        <text x="330" y="698" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="36" font-weight="700" fill="{ink}">{w1}</text>
        <line x1="540" y1="765" x2="540" y2="835" stroke="{accent}" stroke-width="10"/>
        <polygon points="512,815 568,815 540,858" fill="{accent}"/>
        <text x="230" y="960" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="48" font-weight="700" fill="#111111">02</text>
        <text x="330" y="956" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="36" font-weight="700" fill="{ink}">{w2}</text>
        <line x1="540" y1="1023" x2="540" y2="1093" stroke="{tertiary}" stroke-width="10"/>
        <polygon points="512,1073 568,1073 540,1116" fill="{tertiary}"/>
        <text x="230" y="1218" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="48" font-weight="700" fill="#FFFFFF">03</text>
        <text x="330" y="1214" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="36" font-weight="700" fill="{ink}">{w3}</text>
        """
    else:
        cx = 540
        subject_body = f"""
        <rect x="114" y="454" width="880" height="920" rx="18" fill="#000000" fill-opacity="{shadow_op}"/>
        <rect x="100" y="440" width="880" height="920" rx="18" fill="{card}" stroke="{ink}" stroke-width="5"/>
        <rect x="130" y="470" width="820" height="580" rx="12" fill="url(#voxHero)"/>
        <circle cx="{cx}" cy="760" r="210" fill="{accent}" fill-opacity="0.22"/>
        <polygon points="340,940 540,620 740,940" fill="{secondary}" fill-opacity="0.82"/>
        <polygon points="460,940 620,690 790,940" fill="{tertiary}" fill-opacity="0.72"/>
        <rect x="200" y="936" width="680" height="16" rx="4" fill="{ink}"/>
        """
        callout_body = f"""
        <circle cx="{cx}" cy="760" r="150" fill="none" stroke="{accent}" stroke-width="6" stroke-dasharray="16,10"/>
        <circle cx="{cx}" cy="620" r="22" fill="{accent}" stroke="{ink}" stroke-width="5"/>
        <line x1="170" y1="1150" x2="910" y2="1150" stroke="{ink}" stroke-width="6"/>
        <circle cx="240" cy="1150" r="18" fill="{secondary}" stroke="{ink}" stroke-width="4"/>
        <circle cx="540" cy="1150" r="22" fill="{accent}" stroke="{ink}" stroke-width="5"/>
        <circle cx="840" cy="1150" r="18" fill="{tertiary}" stroke="{ink}" stroke-width="4"/>
        <text x="240" y="1215" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="22" font-weight="700" fill="{muted}">{w1}</text>
        <text x="540" y="1218" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="24" font-weight="700" fill="{ink}">{w2}</text>
        <text x="840" y="1215" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="22" font-weight="700" fill="{muted}">{w3}</text>
        <rect x="170" y="1265" width="740" height="58" rx="8" fill="{accent}"/>
        <text x="540" y="1305" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="28" font-weight="700" fill="#111111">{scene_tag} · {short_head}</text>
        """

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="{SVG_NS}" width="1080" height="1920" viewBox="0 0 1080 1920">
  <defs>
    <linearGradient id="voxSea" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{'#0F172A' if bg_is_dark else '#E2E8F0'}"/>
      <stop offset="100%" stop-color="{'#1E293B' if bg_is_dark else '#CBD5E1'}"/>
    </linearGradient>
    <linearGradient id="voxHero" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{'#111827' if bg_is_dark else '#F8FAFC'}"/>
      <stop offset="100%" stop-color="{'#1F2937' if bg_is_dark else '#E5E7EB'}"/>
    </linearGradient>
  </defs>
  <g id="layer-bg">
    <rect width="1080" height="1920" fill="{bg}"/>
    {''.join(grid_lines)}
  </g>
  <g id="layer-subject">
    {subject_body}
  </g>
  <g id="layer-callout">
    {callout_body}
  </g>
</svg>"""


class GeminiVoxSVGGenerator:
    """Authors 3-layer bespoke line-matched SVGs via Gemini and compiles them into animated 30fps MP4 clips."""

    provider_name = "gemini_vox_svg"
    model_name = "gemini-animated-motion-v2"

    def __init__(self, settings: Settings | None = None, use_mock: bool = False, cost_hooks: Any = None):
        self.settings = settings or get_settings()
        self.use_mock = use_mock
        self.cost_hooks = cost_hooks

    def generate(
        self,
        *,
        narration_segment: str,
        visual_description: str,
        generation_prompt: str,
        visual_type: str,
        headline: str = "",
        topic: str = "",
        scene_index: int = 0,
        duration_sec: float = 4.5,
        seed_offset: int = 0,
        corrective_hint: str = "",
        palette_colors: dict[str, str] | None = None,
        animation_preset: str = "editorial_cutout",
        style_notes: str = "",
        reference_style: str = "",
        animate_to_mp4: bool = True,
        width: int = 1080,
        height: int = 1920,
    ) -> OriginalVisualResult:
        pal = palette_colors or {}
        theme_mode, bg_hex, ink_hex, accent_hex, sec_hex = resolve_locked_palette_theme(
            pal, style_notes=style_notes, reference_style=reference_style
        )
        is_wide = width > height

        palette_note = (
            f"LOCKED {theme_mode.upper()} THEME (keep EXACT same backdrop across every scene — do NOT switch light/dark): "
            f"Backdrop {bg_hex}, main ink/strokes {ink_hex}, primary accent {accent_hex}, secondary accent {sec_hex}."
        )
        style_directive = reference_style or style_notes or "Vox-style investigative visual journalism"

        def _adapt_svg_aspect(svg_raw: str) -> str:
            """Re-frame 1080x1920 procedural artwork cleanly onto a 16:9 widescreen canvas when width > height."""
            if not is_wide:
                return svg_raw
            m = re.search(r'<g\b[^>]*id="layer-subject"[^>]*>([\s\S]*?)</g>', svg_raw)
            m_call = re.search(r'<g\b[^>]*id="layer-callout"[^>]*>([\s\S]*?)</g>', svg_raw)
            subj = m.group(1) if m else ""
            call = m_call.group(1) if m_call else ""
            grid_lines = "".join(
                f'<line x1="{gx}" y1="0" x2="{gx}" y2="{height}" stroke="{ink_hex}" stroke-opacity="0.06" stroke-width="1"/>'
                for gx in range(0, width + 1, 64)
            ) + "".join(
                f'<line x1="0" y1="{gy}" x2="{width}" y2="{gy}" stroke="{ink_hex}" stroke-opacity="0.06" stroke-width="1"/>'
                for gy in range(0, height + 1, 64)
            )
            return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="{SVG_NS}" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <g id="layer-bg">
    <rect width="{width}" height="{height}" fill="{bg_hex}"/>
    {grid_lines}
  </g>
  <g id="layer-subject">
    <g transform="translate({int(width/2 - 540*0.66)}, {int(height/2 - 920*0.66)}) scale(0.66)">
      {subj}
    </g>
  </g>
  <g id="layer-callout">
    <g transform="translate({int(width/2 - 540*0.66)}, {int(height/2 - 920*0.66)}) scale(0.66)">
      {call}
    </g>
  </g>
</svg>'''

        def _compile_result(svg_xml: str, provider: str, model: str, source_type: str, licensor: str, lic_name: str) -> OriginalVisualResult:
            if animate_to_mp4:
                mp4_bytes, preview_png = render_three_layer_motion_mp4(
                    svg_xml=svg_xml,
                    duration_sec=duration_sec,
                    animation_preset=animation_preset,
                    accent_hex=accent_hex,
                    fallback_bg=bg_hex,
                    ffmpeg_bin=self.settings.ffmpeg_bin,
                    width=width,
                    height=height,
                )
                return OriginalVisualResult(
                    media_bytes=mp4_bytes,
                    asset_type="scene_video",
                    mime_type="video/mp4",
                    ext="mp4",
                    width=width,
                    height=height,
                    duration_sec=duration_sec,
                    provider=provider,
                    model=model,
                    source_type=source_type,
                    licensor_name=licensor,
                    license_name=lic_name,
                    svg_source=svg_xml,
                    preview_image_bytes=preview_png,
                )
            png_bytes = rasterize_svg_to_png(
                svg_xml, ffmpeg_bin=self.settings.ffmpeg_bin, width=width, height=height
            )
            return OriginalVisualResult(
                media_bytes=png_bytes,
                asset_type="scene_image",
                mime_type="image/png",
                ext="png",
                width=width,
                height=height,
                duration_sec=duration_sec,
                provider=provider,
                model=model,
                source_type=source_type,
                licensor_name=licensor,
                license_name=lic_name,
                svg_source=svg_xml,
                preview_image_bytes=png_bytes,
            )

        if self.use_mock:
            svg_xml = _adapt_svg_aspect(
                build_procedural_vox_svg(
                    visual_type=visual_type,
                    scene_index=scene_index,
                    narration_segment=narration_segment,
                    headline=headline,
                    topic=topic,
                    seed_offset=seed_offset,
                    palette_colors=pal,
                )
            )
            return _compile_result(
                svg_xml,
                "procedural_vox_svg",
                "procedural-motion-v2",
                "channel_owned",
                "channel_owner",
                "Original animated procedural SVG clip (mock mode)",
            )

        from app.providers.factory import get_llm_provider

        llm = get_llm_provider(use_mock=False, cost_hooks=self.cost_hooks)
        variation_note = f"Creative variation #{seed_offset + 1}: use a fresh visual metaphor & composition." if seed_offset > 0 else ""
        hint_note = f"IMPORTANT CORRECTION: {corrective_hint}" if corrective_hint else ""
        safe_bounds_txt = "x=160..1760, y=140..880" if is_wide else "x=90..990, y=390..1420"
        prompt = (
            f"Design a 3-layer animated {width}x{height} SVG scene for Scene {scene_index + 1}.\n"
            f"Target Video Style to Replicate: {style_directive}\n"
            f"Style Visual Recipe: {style_notes or style_directive}\n"
            f"Video Topic: {topic}\n"
            f"Spoken Narration Line (illustrate THIS exact idea): \"{narration_segment}\"\n"
            f"Visual Type: {visual_type}\n"
            f"Visual Direction: {visual_description}\n"
            f"Scene Prompt: {generation_prompt}\n"
            f"On-Screen Headline (drawn separately above safe zone — do NOT duplicate in huge text): {headline}\n"
            f"Color Palette: {palette_note}\n"
            f"Use <g id=\"layer-bg\">, <g id=\"layer-subject\">, and <g id=\"layer-callout\">.\n"
            f"{variation_note}\n{hint_note}\n"
            f"Keep ALL primary artwork inside {safe_bounds_txt}. Do NOT invent unsourced percentages/numbers or draw divider lines across text. "
            f"Return ONLY raw <svg width=\"{width}\" height=\"{height}\" viewBox=\"0 0 {width} {height}\">...</svg>."
        )

        last_err = ""
        for attempt in range(2):
            try:
                attempt_prompt = (
                    prompt
                    if attempt == 0
                    else f"{prompt}\nPrevious SVG failed validation ({last_err}). Fix XML syntax and include at least 18 concrete shapes across <g id='layer-bg'>, <g id='layer-subject'>, <g id='layer-callout'>."
                )
                result = llm.generate(
                    prompt=attempt_prompt,
                    system_instruction=ANIMATED_SVG_DIRECTOR_SYSTEM,
                )
                clean_svg, shape_count = sanitize_and_validate_svg(
                    result.text, min_shapes=6, width=width, height=height
                )
                logger.info(
                    "Generated 3-layer animated %dx%d SVG for scene %d (%d shapes via %s)",
                    width,
                    height,
                    scene_index + 1,
                    shape_count,
                    llm.model_name,
                )
                return _compile_result(
                    clean_svg,
                    self.provider_name,
                    self.model_name,
                    "ai_generated",
                    "gemini_vox_svg",
                    f"100% original animated motion-graphics scene authored via {llm.model_name}",
                )
            except Exception as exc:
                last_err = str(exc)
                logger.warning("Gemini Animated SVG attempt %d failed for scene %d: %s", attempt + 1, scene_index + 1, last_err)

        svg_xml = _adapt_svg_aspect(
            build_procedural_vox_svg(
                visual_type=visual_type,
                scene_index=scene_index,
                narration_segment=narration_segment,
                headline=headline,
                topic=topic,
                seed_offset=seed_offset,
                palette_colors=pal,
            )
        )
        return _compile_result(
            svg_xml,
            "procedural_vox_svg",
            "procedural-motion-v2",
            "channel_owned",
            "channel_owner",
            "Original animated procedural SVG clip",
        )


class CloudflareFluxGenerator:
    """Zero-credit-card Cloudflare Workers AI FLUX.1-schnell original image generator (10k neurons/day free)."""

    provider_name = "cloudflare_flux"

    def __init__(
        self,
        settings: Settings | None = None,
        account_id_override: str = "",
        api_token_override: str = "",
    ):
        self.settings = settings or get_settings()
        self.account_id = (account_id_override or self.settings.cloudflare_account_id or "").strip()
        self.api_token = (api_token_override or self.settings.cloudflare_ai_api_token or "").strip()
        self.model_name = self.settings.cloudflare_image_model

    @property
    def is_configured(self) -> bool:
        return bool(self.account_id and self.api_token)

    def generate(self, *, prompt: str, num_steps: int = 4) -> OriginalVisualResult:
        if not self.is_configured:
            raise RuntimeError("Cloudflare Workers AI credentials are not configured.")
        url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{self.model_name}"
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }
        resp = httpx.post(url, headers=headers, json={"prompt": prompt, "num_steps": num_steps}, timeout=60.0)
        if resp.status_code != 200:
            raise RuntimeError(f"Cloudflare FLUX returned HTTP {resp.status_code}: {resp.text[:240]}")

        ct = (resp.headers.get("content-type") or "").lower()
        if "application/json" in ct:
            body = resp.json()
            b64_img = (body.get("result") or {}).get("image")
            if not b64_img:
                raise RuntimeError(f"Cloudflare FLUX JSON missing result.image: {str(body)[:240]}")
            raw = base64.b64decode(b64_img)
            mime, ext = ("image/png", "png") if raw.startswith(b"\x89PNG") else ("image/jpeg", "jpg")
        else:
            raw = resp.content
            mime, ext = ("image/png", "png") if ("png" in ct or raw.startswith(b"\x89PNG")) else ("image/jpeg", "jpg")

        if len(raw) < 4096:
            raise RuntimeError(f"Cloudflare FLUX returned unexpectedly small image ({len(raw)} bytes).")
        return OriginalVisualResult(
            media_bytes=raw,
            asset_type="scene_image",
            mime_type=mime,
            ext=ext,
            width=1024,
            height=1024,
            provider=self.provider_name,
            model=self.model_name,
            source_type="ai_generated",
            licensor_name="cloudflare_workers_ai",
            license_name=f"Original AI artwork via Cloudflare Workers AI ({self.model_name})",
            preview_image_bytes=raw,
        )


class HuggingFaceFluxGenerator:
    """Optional free-tier Hugging Face Inference API FLUX.1-schnell original image generator."""

    provider_name = "huggingface_flux"

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model_name = self.settings.huggingface_image_model

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.huggingface_api_key.strip())

    def generate(self, *, prompt: str) -> OriginalVisualResult:
        if not self.is_configured:
            raise RuntimeError("Hugging Face API token is not configured.")
        url = f"https://router.huggingface.co/hf-inference/models/{self.model_name}"
        headers = {
            "Authorization": f"Bearer {self.settings.huggingface_api_key.strip()}",
            "Content-Type": "application/json",
        }
        payload = {"inputs": prompt, "parameters": {"width": 768, "height": 1344}}
        resp = httpx.post(url, headers=headers, json=payload, timeout=90.0)
        if resp.status_code != 200:
            raise RuntimeError(f"Hugging Face FLUX returned HTTP {resp.status_code}: {resp.text[:240]}")
        raw = resp.content
        if len(raw) < 4096:
            raise RuntimeError(f"Hugging Face FLUX returned invalid image bytes ({len(raw)}).")
        ct = (resp.headers.get("content-type") or "").lower()
        mime, ext = ("image/png", "png") if ("png" in ct or raw.startswith(b"\x89PNG")) else ("image/jpeg", "jpg")
        return OriginalVisualResult(
            media_bytes=raw,
            asset_type="scene_image",
            mime_type=mime,
            ext=ext,
            width=768,
            height=1344,
            provider=self.provider_name,
            model=self.model_name,
            source_type="ai_generated",
            licensor_name="huggingface_inference",
            license_name=f"Original AI artwork via Hugging Face ({self.model_name})",
            preview_image_bytes=raw,
        )


def _build_styled_raster_prompt(
    *,
    narration_segment: str,
    generation_prompt: str,
    vox_mode: bool,
    voxel_mode: bool,
    style_notes: str = "",
    reference_style: str = "",
    corrective_hint: str = "",
) -> str:
    base = (generation_prompt or narration_segment or "").strip()
    if reference_style or style_notes:
        style = (
            f"Match visual aesthetic of '{reference_style or style_notes}', "
            f"{style_notes[:160]}, center framed vertical 9:16 composition, no text, no watermarks"
        )
    elif vox_mode:
        style = (
            "Vox-style editorial collage illustration, warm newsprint paper texture, subtle ink linework, "
            "bold yellow #FACC15 and deep charcoal accents, journalistic visual storytelling, center framed vertical 9:16, "
            "no text, no watermarks"
        )
    elif voxel_mode:
        style = (
            "3D isometric voxel art diorama, crisp cubic blocks, stylized miniature world, "
            "soft global illumination, center framed vertical 9:16, no text, no watermarks"
        )
    else:
        style = (
            "original cinematic editorial illustration, crisp lighting, rich color contrast, "
            "center framed vertical 9:16 composition, no text, no watermarks"
        )
    parts = [p for p in (base, corrective_hint, style) if p and p.strip()]
    return ". ".join(parts)


class OriginalVisualGenerator:
    """Routes every scene strictly to 100% original animated MP4 clips (NEVER leaves static images when video scenes are generated)."""

    def __init__(
        self,
        settings: Settings | None = None,
        use_mock: bool = False,
        cloudflare_account_id: str = "",
        cloudflare_api_token: str = "",
        llm_cost_hooks: Any = None,
    ):
        self.settings = settings or get_settings()
        self.use_mock = use_mock
        self.svg_gen = GeminiVoxSVGGenerator(settings=self.settings, use_mock=use_mock, cost_hooks=llm_cost_hooks)
        self.cf_gen = CloudflareFluxGenerator(
            settings=self.settings,
            account_id_override=cloudflare_account_id,
            api_token_override=cloudflare_api_token,
        )
        self.hf_gen = HuggingFaceFluxGenerator(settings=self.settings)

    def _animate_raster_result(
        self,
        raster_res: OriginalVisualResult,
        *,
        narration_segment: str,
        headline: str,
        duration_sec: float,
        animation_preset: str,
        accent_hex: str,
        width: int = 1080,
        height: int = 1920,
    ) -> OriginalVisualResult:
        mp4_bytes = animate_raster_to_motion_mp4(
            image_bytes=raster_res.media_bytes,
            ext=raster_res.ext,
            narration_segment=narration_segment,
            headline=headline,
            duration_sec=duration_sec,
            animation_preset=animation_preset,
            accent_hex=accent_hex,
            ffmpeg_bin=self.settings.ffmpeg_bin,
            width=width,
            height=height,
        )
        return OriginalVisualResult(
            media_bytes=mp4_bytes,
            asset_type="scene_video",
            mime_type="video/mp4",
            ext="mp4",
            width=width,
            height=height,
            duration_sec=duration_sec,
            provider=raster_res.provider,
            model=f"{raster_res.model}-motion",
            source_type=raster_res.source_type,
            licensor_name=raster_res.licensor_name,
            license_name=raster_res.license_name,
            preview_image_bytes=raster_res.preview_image_bytes or raster_res.media_bytes,
        )

    def generate_visual_for_scene(
        self,
        *,
        narration_segment: str,
        visual_description: str,
        generation_prompt: str,
        visual_type: str,
        headline: str = "",
        topic: str = "",
        scene_index: int = 0,
        duration_sec: float = 4.5,
        vox_mode: bool = False,
        voxel_mode: bool = False,
        seed_offset: int = 0,
        corrective_hint: str = "",
        palette_colors: dict[str, str] | None = None,
        animation_preset: str = "editorial_cutout",
        style_notes: str = "",
        reference_style: str = "",
        animate_to_mp4: bool = True,
        width: int = 1080,
        height: int = 1920,
    ) -> OriginalVisualResult:
        """Produce a 100% original animated MP4 scene clip tailored to this narration line and video style."""
        vt = (visual_type or "").strip().lower()
        pal = palette_colors or {}
        accent_hex = pal.get("accent") or "#FACC15"
        prefer_svg_first = (vox_mode or vt in DIAGRAM_VISUAL_TYPES) and self.settings.ai_svg_illustration_enabled

        # 1. Bespoke 3-layer SVG -> Animated MP4 for diagrams, maps, charts, and animated explainers
        if prefer_svg_first:
            return self.svg_gen.generate(
                narration_segment=narration_segment,
                visual_description=visual_description,
                generation_prompt=generation_prompt,
                visual_type=vt,
                headline=headline,
                topic=topic,
                scene_index=scene_index,
                duration_sec=duration_sec,
                seed_offset=seed_offset,
                corrective_hint=corrective_hint,
                palette_colors=pal,
                animation_preset=animation_preset,
                style_notes=style_notes,
                reference_style=reference_style,
                animate_to_mp4=animate_to_mp4,
                width=width,
                height=height,
            )

        styled_prompt = _build_styled_raster_prompt(
            narration_segment=narration_segment,
            generation_prompt=generation_prompt,
            vox_mode=vox_mode,
            voxel_mode=voxel_mode,
            style_notes=style_notes,
            reference_style=reference_style,
            corrective_hint=corrective_hint,
        )

        # 2. Optional zero-credit-card Cloudflare Workers AI FLUX.1-schnell -> animated MP4
        if not self.use_mock and self.cf_gen.is_configured:
            try:
                raster = self.cf_gen.generate(prompt=styled_prompt)
                if animate_to_mp4:
                    return self._animate_raster_result(
                        raster,
                        narration_segment=narration_segment,
                        headline=headline,
                        duration_sec=duration_sec,
                        animation_preset=animation_preset,
                        accent_hex=accent_hex,
                        width=width,
                        height=height,
                    )
                return raster
            except Exception as exc:
                logger.warning("Cloudflare FLUX failed for scene %d, falling back: %s", scene_index + 1, exc)

        # 3. Optional free-tier Hugging Face FLUX.1-schnell -> animated MP4
        if not self.use_mock and self.hf_gen.is_configured:
            try:
                raster = self.hf_gen.generate(prompt=styled_prompt)
                if animate_to_mp4:
                    return self._animate_raster_result(
                        raster,
                        narration_segment=narration_segment,
                        headline=headline,
                        duration_sec=duration_sec,
                        animation_preset=animation_preset,
                        accent_hex=accent_hex,
                        width=width,
                        height=height,
                    )
                return raster
            except Exception as exc:
                logger.warning("Hugging Face FLUX failed for scene %d, falling back: %s", scene_index + 1, exc)

        # 4. Always-on $0 zero-key engine: bespoke 3-layer Gemini SVG -> Animated 30fps MP4
        return self.svg_gen.generate(
            narration_segment=narration_segment,
            visual_description=visual_description,
            generation_prompt=generation_prompt,
            visual_type=vt,
            headline=headline,
            topic=topic,
            scene_index=scene_index,
            duration_sec=duration_sec,
            seed_offset=seed_offset,
            corrective_hint=corrective_hint,
            palette_colors=pal,
            animation_preset=animation_preset,
            style_notes=style_notes,
            reference_style=reference_style,
            animate_to_mp4=animate_to_mp4,
            width=width,
            height=height,
        )
