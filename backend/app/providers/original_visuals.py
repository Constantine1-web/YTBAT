"""100% Original Zero-Stock AI Visuals Engine: bespoke Vox SVG illustrations + optional free FLUX providers."""

from __future__ import annotations

import base64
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

VOX_ART_DIRECTOR_SYSTEM = """You are a senior motion-graphics illustrator for Vox-style investigative YouTube Shorts.
Generate a SINGLE standalone, crisp 1080x1920 vertical SVG editorial illustration depicting the EXACT spoken narration line.

HARD RULES:
1. Output ONLY raw valid XML starting with <svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920"> and ending with </svg>. No markdown fences, no commentary.
2. NEVER use <script>, <image>, <foreignObject>, <iframe>, external URLs, or event handler attributes.
3. SAFE ZONE: Keep ALL primary artwork, characters, maps, charts, diagrams, and callout boxes strictly inside x=80..1000 and y=380..1440. The top area (y=0..360) is reserved for the animated yellow highlighter headline; the bottom area (y=1470..1920) is reserved for Shorts captions.
4. VISUAL CRAFT:
   - Include a clean full-canvas background rect plus subtle graph-paper grid lines (stroke-opacity="0.06").
   - Define 2-4 crisp <linearGradient> or <radialGradient> fills in <defs> for depth and editorial polish.
   - Draw 22 to 48 concrete, well-proportioned layered vector shapes (<path>, <rect>, <circle>, <ellipse>, <polygon>, <line>, <polyline>) illustrating the ACTUAL physical subject or concept in the spoken line (ships, locks, buildings, maps, timelines, bar charts, cutaways, arrows, documents, icons, landscapes, water, silhouettes).
   - Use sharp Vox editorial typography ONLY for minimal diagram labels/numbers (1-3 words max per label), font-family="Liberation Sans, DejaVu Sans, sans-serif". Avoid long sentences or overlapping text.
   - Never leave a large empty center or draw just 1-2 generic circles/boxes. Make it look like a genuine Vox visual journalism frame!
"""


@dataclass(frozen=True)
class OriginalVisualResult:
    """Generated original visual asset ready to store and animate in FFmpeg."""

    media_bytes: bytes
    asset_type: str  # always "scene_image"
    mime_type: str
    ext: str
    width: int
    height: int
    provider: str
    model: str
    source_type: str  # "ai_generated" or "channel_owned"
    licensor_name: str
    license_name: str
    attribution_required: bool = False
    attribution_text: str | None = None
    svg_source: str | None = None


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _extract_svg_block(raw_text: str) -> str:
    text = (raw_text or "").strip()
    # Remove markdown fences if model included them
    text = re.sub(r"^```(?:svg|xml|html)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    m = re.search(r"<svg\b[\s\S]*?</svg>", text, flags=re.IGNORECASE)
    if not m:
        raise ValueError("No <svg>...</svg> element found in model output.")
    return m.group(0).strip()


def sanitize_and_validate_svg(raw_text: str, min_shapes: int = 6) -> tuple[str, int]:
    """Extract, sanitize dangerous/external constructs, enforce 1080x1920 viewBox, and count vector shapes."""
    svg_str = _extract_svg_block(raw_text)
    # Strip XML declaration / DOCTYPE / entity bombs if present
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

    # Walk tree and strip forbidden elements and unsafe attributes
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
                # Allow benign xmlns attribute values containing w3.org; remove external resource refs
                if "w3.org/2000/svg" not in low_val and "w3.org/1999/xlink" not in low_val:
                    del node.attrib[attr_name]

    _clean_node(root)

    # Enforce strict 9:16 vertical canvas dimensions (do NOT duplicate xmlns when ET already emits it from namespace!)
    root.attrib.pop("xmlns", None)
    if "}" not in root.tag:
        root.attrib["xmlns"] = SVG_NS
    root.attrib["width"] = "1080"
    root.attrib["height"] = "1920"
    if not root.attrib.get("viewBox"):
        root.attrib["viewBox"] = "0 0 1080 1920"

    shape_count = sum(1 for el in root.iter() if _local_tag(el.tag) in SHAPE_TAGS)
    if shape_count < min_shapes:
        raise ValueError(f"SVG too sparse ({shape_count} shapes < {min_shapes} minimum).")

    clean_xml = ET.tostring(root, encoding="unicode")
    # Ensure librsvg always sees a crisp XML header + xmlns
    if not clean_xml.startswith("<?xml"):
        clean_xml = f'<?xml version="1.0" encoding="UTF-8"?>\n{clean_xml}'
    return clean_xml, shape_count


def rasterize_svg_to_png(svg_xml: str, ffmpeg_bin: str = "ffmpeg", width: int = 1080, height: int = 1920) -> bytes:
    """Rasterize validated SVG XML into a sharp 1080x1920 PNG via FFmpeg librsvg."""
    if shutil.which(ffmpeg_bin) is None:
        raise RuntimeError(f"{ffmpeg_bin} binary not found for SVG rasterization.")

    with tempfile.TemporaryDirectory(prefix="ytbat_svg_") as tmp_dir:
        svg_path = Path(tmp_dir) / "scene.svg"
        png_path = Path(tmp_dir) / "scene.png"
        svg_path.write_text(svg_xml, encoding="utf-8")

        res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(svg_path),
                "-vf",
                f"scale={width}:{height}",
                "-frames:v",
                "1",
                str(png_path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if res.returncode != 0 or not png_path.exists():
            raise RuntimeError(f"FFmpeg SVG rasterization failed (rc={res.returncode}): {res.stderr[-300:]}")
        raw = png_path.read_bytes()
        if len(raw) < 4096 or not raw.startswith(b"\x89PNG"):
            raise RuntimeError(f"Rasterized PNG invalid or too small ({len(raw)} bytes).")
        return raw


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
) -> str:
    """Deterministic multi-layered 1080x1920 Vox-style SVG vector graphic (safe-zone x=80..1000, y=380..1440)."""
    warm = (scene_index + seed_offset) % 2 == 0
    bg = "#EFECE4" if warm else "#13161E"
    card = "#FFFFFF" if warm else "#1B1F2B"
    ink = "#18181B" if warm else "#F3F1F8"
    muted = "#64748B" if warm else "#94A3B8"
    grid = "#18181B" if warm else "#FFFFFF"
    accent = "#FACC15"
    secondary = "#2563EB" if warm else "#38BDF8"
    tertiary = "#DC2626" if warm else "#F87171"
    shadow_op = "0.14" if warm else "0.42"

    # Extract subtle deterministic seed variations from topic + narration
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
    key_words = [w.upper() for w in re.findall(r"[A-Za-z0-9$%]{3,}", narration_segment or topic)][:4]
    w1 = html.escape((key_words[0] if len(key_words) > 0 else "PHASE 1")[:10])
    w2 = html.escape((key_words[1] if len(key_words) > 1 else "DATA")[:10])
    w3 = html.escape((key_words[2] if len(key_words) > 2 else "SIGNAL")[:10])

    vt = (visual_type or "").lower()
    if vt == "data_viz" or (vt not in {"animated_map", "motion_graphic"} and scene_index % 4 == 1):
        # Multi-bar investigative chart with trendline & highlight column
        bars = []
        heights = [190 + (digest[i] % 240) for i in range(5)]
        peak_i = heights.index(max(heights))
        for i, h in enumerate(heights):
            bx = 165 + i * 155
            by = 1230 - h
            fill = accent if i == peak_i else (secondary if i % 2 == 0 else muted)
            lbl = html.escape((key_words[i] if i < len(key_words) else f"PT {i+1}")[:7])
            bars.append(f'<rect x="{bx}" y="{by}" width="110" height="{h}" rx="6" fill="{fill}"/>')
            bars.append(
                f'<text x="{bx + 55}" y="1282" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" '
                f'font-size="22" font-weight="700" fill="{muted}">{lbl}</text>'
            )
            bars.append(
                f'<text x="{bx + 55}" y="{by - 18}" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" '
                f'font-size="24" font-weight="700" fill="{ink}">{18 + (digest[i] % 82)}%</text>'
            )
        pts = " ".join(f"{220 + i * 155},{1230 - h - 62}" for i, h in enumerate(heights))
        body = f"""
        <rect x="114" y="454" width="880" height="920" rx="18" fill="#000000" fill-opacity="{shadow_op}"/>
        <rect x="100" y="440" width="880" height="920" rx="18" fill="{card}" stroke="{ink}" stroke-width="5"/>
        <rect x="100" y="440" width="880" height="16" fill="{accent}"/>
        <text x="150" y="530" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="26" font-weight="700" fill="{muted}">{scene_tag} · COMPARATIVE DATA</text>
        <text x="150" y="592" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="44" font-weight="700" fill="{ink}">{short_head}</text>
        <line x1="150" y1="680" x2="930" y2="680" stroke="{ink}" stroke-opacity="0.12" stroke-width="2" stroke-dasharray="10,8"/>
        <line x1="150" y1="860" x2="930" y2="860" stroke="{ink}" stroke-opacity="0.12" stroke-width="2" stroke-dasharray="10,8"/>
        <line x1="150" y1="1040" x2="930" y2="1040" stroke="{ink}" stroke-opacity="0.12" stroke-width="2" stroke-dasharray="10,8"/>
        <line x1="145" y1="1230" x2="935" y2="1230" stroke="{ink}" stroke-width="5"/>
        {''.join(bars)}
        <polyline points="{pts}" fill="none" stroke="{tertiary}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
        {''.join(f'<circle cx="{220 + i * 155}" cy="{1230 - h - 62}" r="11" fill="{card}" stroke="{tertiary}" stroke-width="5"/>' for i, h in enumerate(heights))}
        """
    elif vt == "animated_map" or (vt not in {"motion_graphic"} and scene_index % 4 == 2):
        # Cartographic editorial map board with landmasses, route arcs & yellow pins
        px1, py1 = 260 + (digest[0] % 80), 820 + (digest[1] % 90)
        px2, py2 = 720 + (digest[2] % 90), 700 + (digest[3] % 110)
        px3, py3 = 520 + (digest[4] % 90), 1090 + (digest[5] % 70)
        body = f"""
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
        # Three-step causal schematic flow diagram
        body = f"""
        <rect x="114" y="454" width="880" height="920" rx="18" fill="#000000" fill-opacity="{shadow_op}"/>
        <rect x="100" y="440" width="880" height="920" rx="18" fill="{card}" stroke="{ink}" stroke-width="5"/>
        <rect x="100" y="440" width="880" height="16" fill="{secondary}"/>
        <text x="540" y="535" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="34" font-weight="700" fill="{ink}">{short_head}</text>
        <rect x="170" y="610" width="740" height="150" rx="14" fill="{bg}" stroke="{ink}" stroke-width="4"/>
        <rect x="170" y="610" width="120" height="150" rx="14" fill="{secondary}"/>
        <text x="230" y="702" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="48" font-weight="700" fill="#FFFFFF">01</text>
        <text x="330" y="698" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="36" font-weight="700" fill="{ink}">{w1}</text>
        <line x1="540" y1="765" x2="540" y2="835" stroke="{accent}" stroke-width="10"/>
        <polygon points="512,815 568,815 540,858" fill="{accent}"/>
        <rect x="170" y="868" width="740" height="150" rx="14" fill="{bg}" stroke="{ink}" stroke-width="4"/>
        <rect x="170" y="868" width="120" height="150" rx="14" fill="{accent}"/>
        <text x="230" y="960" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="48" font-weight="700" fill="#111111">02</text>
        <text x="330" y="956" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="36" font-weight="700" fill="{ink}">{w2}</text>
        <line x1="540" y1="1023" x2="540" y2="1093" stroke="{tertiary}" stroke-width="10"/>
        <polygon points="512,1073 568,1073 540,1116" fill="{tertiary}"/>
        <rect x="170" y="1126" width="740" height="150" rx="14" fill="{bg}" stroke="{ink}" stroke-width="4"/>
        <rect x="170" y="1126" width="120" height="150" rx="14" fill="{tertiary}"/>
        <text x="230" y="1218" text-anchor="middle" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="48" font-weight="700" fill="#FFFFFF">03</text>
        <text x="330" y="1214" font-family="Liberation Sans, DejaVu Sans, sans-serif" font-size="36" font-weight="700" fill="{ink}">{w3}</text>
        """
    else:
        # Layered geometric editorial dossier / historical timeline illustration
        cx = 540
        body = f"""
        <rect x="114" y="454" width="880" height="920" rx="18" fill="#000000" fill-opacity="{shadow_op}"/>
        <rect x="100" y="440" width="880" height="920" rx="18" fill="{card}" stroke="{ink}" stroke-width="5"/>
        <rect x="130" y="470" width="820" height="580" rx="12" fill="url(#voxHero)"/>
        <circle cx="{cx}" cy="760" r="210" fill="{accent}" fill-opacity="0.22"/>
        <circle cx="{cx}" cy="760" r="150" fill="none" stroke="{accent}" stroke-width="6" stroke-dasharray="16,10"/>
        <polygon points="340,940 540,620 740,940" fill="{secondary}" fill-opacity="0.82"/>
        <polygon points="460,940 620,690 790,940" fill="{tertiary}" fill-opacity="0.72"/>
        <rect x="200" y="936" width="680" height="16" rx="4" fill="{ink}"/>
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
      <stop offset="0%" stop-color="{'#E2E8F0' if warm else '#0F172A'}"/>
      <stop offset="100%" stop-color="{'#CBD5E1' if warm else '#1E293B'}"/>
    </linearGradient>
    <linearGradient id="voxHero" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{'#F8FAFC' if warm else '#111827'}"/>
      <stop offset="100%" stop-color="{'#E5E7EB' if warm else '#1F2937'}"/>
    </linearGradient>
  </defs>
  <rect width="1080" height="1920" fill="{bg}"/>
  {''.join(grid_lines)}
  {body}
</svg>"""


class GeminiVoxSVGGenerator:
    """Authors bespoke line-matched Vox editorial SVG illustrations via the free-tier Gemini LLM + FFmpeg librsvg."""

    provider_name = "gemini_vox_svg"
    model_name = "gemini-vox-svg-v1"

    def __init__(self, settings: Settings | None = None, use_mock: bool = False):
        self.settings = settings or get_settings()
        self.use_mock = use_mock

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
        seed_offset: int = 0,
        corrective_hint: str = "",
    ) -> OriginalVisualResult:
        warm = (scene_index + seed_offset) % 2 == 0
        palette_note = (
            "Warm newsprint paper background (#EFECE4), deep charcoal ink (#18181B), Vox yellow (#FACC15), cobalt (#2563EB), crimson (#DC2626)."
            if warm
            else "Midnight editorial slate background (#13161E), crisp ivory ink (#F3F1F8), Vox yellow (#FACC15), cyan (#38BDF8), coral (#F87171)."
        )

        # In mock mode, produce crisp procedural SVG immediately without network calls
        if self.use_mock:
            svg_xml = build_procedural_vox_svg(
                visual_type=visual_type,
                scene_index=scene_index,
                narration_segment=narration_segment,
                headline=headline,
                topic=topic,
                seed_offset=seed_offset,
            )
            png_bytes = rasterize_svg_to_png(svg_xml, ffmpeg_bin=self.settings.ffmpeg_bin)
            return OriginalVisualResult(
                media_bytes=png_bytes,
                asset_type="scene_image",
                mime_type="image/png",
                ext="png",
                width=1080,
                height=1920,
                provider="procedural_vox_svg",
                model="procedural-vox-svg-v1",
                source_type="channel_owned",
                licensor_name="channel_owner",
                license_name="Original procedural Vox editorial SVG (mock mode)",
                svg_source=svg_xml,
            )

        from app.providers.factory import get_llm_provider

        llm = get_llm_provider(use_mock=False)
        variation_note = f"Creative variation #{seed_offset + 1}: use a fresh visual metaphor & composition." if seed_offset > 0 else ""
        hint_note = f"IMPORTANT CORRECTION: {corrective_hint}" if corrective_hint else ""
        prompt = (
            f"Design a bespoke 1080x1920 Vox-style investigative SVG illustration for Scene {scene_index + 1}.\n"
            f"Video Topic: {topic}\n"
            f"Spoken Narration Line (illustrate THIS exact idea): \"{narration_segment}\"\n"
            f"Visual Type: {visual_type}\n"
            f"Visual Direction: {visual_description}\n"
            f"Scene Prompt: {generation_prompt}\n"
            f"On-Screen Headline (drawn separately above y=360 — do NOT duplicate in big text): {headline}\n"
            f"Color Palette: {palette_note}\n"
            f"{variation_note}\n{hint_note}\n"
            f"Keep ALL primary artwork strictly inside x=80..1000, y=380..1440. Return ONLY raw <svg>...</svg>."
        )

        last_err = ""
        for attempt in range(2):
            try:
                attempt_prompt = (
                    prompt
                    if attempt == 0
                    else f"{prompt}\nPrevious SVG failed validation ({last_err}). Fix XML syntax and include at least 18 concrete drawable SVG shapes."
                )
                result = llm.generate(
                    prompt=attempt_prompt,
                    system_instruction=VOX_ART_DIRECTOR_SYSTEM,
                )
                clean_svg, shape_count = sanitize_and_validate_svg(result.text, min_shapes=6)
                png_bytes = rasterize_svg_to_png(clean_svg, ffmpeg_bin=self.settings.ffmpeg_bin)
                logger.info(
                    "Generated bespoke Vox SVG for scene %d (%d shapes, %d bytes PNG via %s)",
                    scene_index + 1,
                    shape_count,
                    len(png_bytes),
                    llm.model_name,
                )
                return OriginalVisualResult(
                    media_bytes=png_bytes,
                    asset_type="scene_image",
                    mime_type="image/png",
                    ext="png",
                    width=1080,
                    height=1920,
                    provider=self.provider_name,
                    model=self.model_name,
                    source_type="ai_generated",
                    licensor_name="gemini_vox_svg",
                    license_name=f"100% original bespoke SVG illustration authored via {llm.model_name}",
                    svg_source=clean_svg,
                )
            except Exception as exc:
                last_err = str(exc)
                logger.warning("GeminiVoxSVG attempt %d failed for scene %d: %s", attempt + 1, scene_index + 1, last_err)

        # Safe original fallback: deterministic layered Vox SVG (still 100% zero-stock!)
        svg_xml = build_procedural_vox_svg(
            visual_type=visual_type,
            scene_index=scene_index,
            narration_segment=narration_segment,
            headline=headline,
            topic=topic,
            seed_offset=seed_offset,
        )
        png_bytes = rasterize_svg_to_png(svg_xml, ffmpeg_bin=self.settings.ffmpeg_bin)
        return OriginalVisualResult(
            media_bytes=png_bytes,
            asset_type="scene_image",
            mime_type="image/png",
            ext="png",
            width=1080,
            height=1920,
            provider="procedural_vox_svg",
            model="procedural-vox-svg-v1",
            source_type="channel_owned",
            licensor_name="channel_owner",
            license_name="Original procedural Vox editorial SVG vector graphic",
            svg_source=svg_xml,
        )


class CloudflareFluxGenerator:
    """Zero-credit-card Cloudflare Workers AI FLUX.1-schnell original image generator (10k neurons/day free)."""

    provider_name = "cloudflare_flux"

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model_name = self.settings.cloudflare_image_model

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.cloudflare_account_id.strip() and self.settings.cloudflare_ai_api_token.strip())

    def generate(self, *, prompt: str, num_steps: int = 4) -> OriginalVisualResult:
        if not self.is_configured:
            raise RuntimeError("Cloudflare Workers AI credentials are not configured.")
        url = (
            f"https://api.cloudflare.com/client/v4/accounts/"
            f"{self.settings.cloudflare_account_id.strip()}/ai/run/{self.model_name}"
        )
        headers = {
            "Authorization": f"Bearer {self.settings.cloudflare_ai_api_token.strip()}",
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
            license_name=f"Original AI image via Cloudflare Workers AI ({self.model_name})",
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
            license_name=f"Original AI image via Hugging Face ({self.model_name})",
        )


def _build_styled_raster_prompt(
    *,
    narration_segment: str,
    generation_prompt: str,
    vox_mode: bool,
    voxel_mode: bool,
    corrective_hint: str = "",
) -> str:
    base = (generation_prompt or narration_segment or "").strip()
    if vox_mode:
        style = (
            "Vox-style editorial collage illustration, warm newsprint paper texture, subtle ink linework, "
            "bold yellow #FACC15 and deep charcoal accents, journalistic visual storytelling, center framed vertical 9:16, "
            "no text, no words, no watermarks"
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
    """Routes every scene strictly to 100% original zero-stock AI art (NEVER calls stock libraries)."""

    def __init__(self, settings: Settings | None = None, use_mock: bool = False):
        self.settings = settings or get_settings()
        self.use_mock = use_mock
        self.svg_gen = GeminiVoxSVGGenerator(settings=self.settings, use_mock=use_mock)
        self.cf_gen = CloudflareFluxGenerator(settings=self.settings)
        self.hf_gen = HuggingFaceFluxGenerator(settings=self.settings)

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
        vox_mode: bool = False,
        voxel_mode: bool = False,
        seed_offset: int = 0,
        corrective_hint: str = "",
    ) -> OriginalVisualResult:
        """Produce a single 100% original scene visual tailored to this exact narration line."""
        vt = (visual_type or "").strip().lower()
        prefer_svg_first = vox_mode and vt in DIAGRAM_VISUAL_TYPES

        # 1. For Vox diagrams/maps/charts, bespoke vector art beats raster diffusion on sharpness & clarity.
        if prefer_svg_first and self.settings.ai_svg_illustration_enabled:
            return self.svg_gen.generate(
                narration_segment=narration_segment,
                visual_description=visual_description,
                generation_prompt=generation_prompt,
                visual_type=vt,
                headline=headline,
                topic=topic,
                scene_index=scene_index,
                seed_offset=seed_offset,
                corrective_hint=corrective_hint,
            )

        styled_prompt = _build_styled_raster_prompt(
            narration_segment=narration_segment,
            generation_prompt=generation_prompt,
            vox_mode=vox_mode,
            voxel_mode=voxel_mode,
            corrective_hint=corrective_hint,
        )

        # 2. Optional zero-credit-card Cloudflare Workers AI FLUX.1-schnell (10k neurons/day free)
        if not self.use_mock and self.cf_gen.is_configured:
            try:
                return self.cf_gen.generate(prompt=styled_prompt)
            except Exception as exc:
                logger.warning("Cloudflare FLUX failed for scene %d, falling back: %s", scene_index + 1, exc)

        # 3. Optional free-tier Hugging Face FLUX.1-schnell
        if not self.use_mock and self.hf_gen.is_configured:
            try:
                return self.hf_gen.generate(prompt=styled_prompt)
            except Exception as exc:
                logger.warning("Hugging Face FLUX failed for scene %d, falling back: %s", scene_index + 1, exc)

        # 4. Always-on $0 zero-key original engine: bespoke Gemini-authored Vox SVG rasterized via FFmpeg librsvg
        return self.svg_gen.generate(
            narration_segment=narration_segment,
            visual_description=visual_description,
            generation_prompt=generation_prompt,
            visual_type=vt,
            headline=headline,
            topic=topic,
            scene_index=scene_index,
            seed_offset=seed_offset,
            corrective_hint=corrective_hint,
        )
