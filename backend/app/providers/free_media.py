"""Zero-cost ($0, zero credit card) visual media provider for YouTube Shorts.

Resolution chain:
  1. Pexels API (if PEXELS_API_KEY configured — free, commercial use, vertical HD MP4 + photos)
  2. Pixabay API (if PIXABAY_API_KEY configured — free, commercial use, MP4 + illustrations)
  3. Zero-key Public Domain & CC Archives:
     - Wikimedia Commons (archival videos & photos)
     - NASA Image & Video Library (public-domain video & imagery)
     - Internet Archive (public-domain & CC0/CC-BY MP4 clips)
     - Openverse Image API (CC0/CC-BY imagery)
  4. FFmpeg Documentary Editorial Card (zero-network, zero-watermark 1080x1920 fallback)
"""

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import textwrap
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.providers.mocks import build_minimal_png

QUERY_STOPWORDS = {
    "vertical", "9:16", "cinematic", "macro", "shot", "frame", "centered", "middle",
    "third", "text", "watermarks", "watermark", "dramatic", "lighting", "natural",
    "film", "grain", "editorial", "style", "high", "contrast", "dark", "clean",
    "the", "and", "with", "for", "from", "into", "onto", "this", "that", "very",
    "zero", "avoid", "leave", "bottom", "top", "uncluttered", "visual", "view",
    "portrait", "photo", "motion", "artwork", "graphic", "vector", "showing",
    "scene", "atmospheric", "background", "color", "grade", "strictly", "center",
    "region", "regions", "upper", "lower", "thirds", "percent", "empty", "clear",
    "margins", "theme", "aesthetic", "moody", "vintage", "shadow", "shadows",
    "slate", "navy", "crimson", "accent", "rich", "sharp", "focus", "focused",
    "primary", "subject", "core", "positioned", "framed", "carefully", "section",
    # Style/format jargon that ruins stock & archive search results
    "voxel", "vox", "isometric", "diorama", "cubic", "blocks", "miniature",
    "vibrant", "infographic", "cutout", "collage", "journalism", "explainer",
    "stylized", "illustration", "animated", "animation", "footage", "clip",
    "camera", "pan", "zoom", "angle", "yellow", "highlighter", "paper",
    "texture", "documentary", "investigative", "composition", "framing",
    "graphics", "visuals", "magicavoxel", "minecraft", "photograph", "image",
}

EVERGREEN_VISUAL_ANCHORS: tuple[str, ...] = (
    "vintage world map",
    "city skyline aerial",
    "historic library archive",
    "earth space satellite",
    "newspaper printing press",
    "suspension bridge architecture",
    "science laboratory research",
    "ocean waves aerial",
)

WIKIMEDIA_USER_AGENT = "YouTubeAutomationStudio/0.2 (https://github.com/Constantine1-web/YTBAT; python-httpx)"
WIKIMEDIA_COMMONS_API = "https://commons.wikimedia.org/w/api.php"
NASA_IMAGES_API = "https://images-api.nasa.gov"
ARCHIVE_SEARCH_API = "https://archive.org/advancedsearch.php"
ARCHIVE_METADATA_API = "https://archive.org/metadata"
NONCOMMERCIAL_LICENSE_RE = re.compile(
    r"(?:^|[^a-z])(?:nc|nd|noncommercial|non-commercial|noderivs)(?:$|[^a-z])|fair use|copyrighted"
)


def _strip_html(raw: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw or "")).strip()


def derive_viewer_card_headline(on_screen_text: str | None, narration_segment: str | None, fallback: str = "") -> str:
    """Produce a clean viewer-facing card headline — NEVER leaking internal storyboard directives."""
    if on_screen_text and on_screen_text.strip():
        return on_screen_text.strip()[:56]
    cleaned = re.sub(r"\s+", " ", (narration_segment or "")).strip()
    if cleaned:
        first_clause = re.split(r"[.!?;:]", cleaned)[0].strip()
        words = first_clause.split()[:6]
        if words:
            return " ".join(words).rstrip(",:-")
    return (fallback or "DOCUMENTED RECORD").strip()[:48]


@dataclass(frozen=True)
class FreeVisualResult:
    media_bytes: bytes
    asset_type: str  # stock_video | scene_image
    mime_type: str
    ext: str
    width: int
    height: int
    provider: str
    model: str
    source_type: str  # pixabay_licensed | explicitly_licensed | public_domain | channel_owned
    licensor_name: str
    license_name: str
    license_url: str | None
    attribution_required: bool
    attribution_text: str | None


def extract_visual_keywords(prompt: str, fallback_topic: str = "") -> str:
    """Distill a verbose generation prompt into 2-4 crisp search keywords for stock/archive APIs."""
    text = f"{prompt} {fallback_topic}"
    tokens = re.findall(r"[A-Za-z0-9]+", text)
    picked: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if len(low) <= 2 or low in QUERY_STOPWORDS:
            continue
        if low not in {p.lower() for p in picked}:
            picked.append(tok)
        if len(picked) >= 4:
            break
    return " ".join(picked) if picked else "history archive"


def build_escalating_queries(
    prompt: str,
    narration_segment: str = "",
    fallback_topic: str = "",
    entity_queries: list[str] | None = None,
    scene_index: int = 0,
) -> list[str]:
    """Build multi-tier concrete queries from specific scene nouns -> narration -> topic -> evergreen anchor."""
    ordered: list[str] = []
    seen: set[str] = set()

    def _add(q: str) -> None:
        clean = re.sub(r"\s+", " ", (q or "")).strip()
        if not clean or len(clean) < 3:
            return
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            ordered.append(clean)

    # Tier 1: Primary distilled keywords from prompt + rotated verified research entities
    t1 = extract_visual_keywords(prompt, "")
    if t1 and t1 != "history archive":
        _add(t1)
    if entity_queries:
        rotated = (
            entity_queries[scene_index % len(entity_queries) :]
            + entity_queries[: scene_index % len(entity_queries)]
        )
        for eq in rotated[:3]:
            _add(extract_visual_keywords(eq, ""))

    # Tier 2: Concrete keywords from spoken narration + topic
    if narration_segment:
        narr_kw = extract_visual_keywords(narration_segment, "")
        if narr_kw and narr_kw != "history archive":
            _add(" ".join(narr_kw.split()[:3]))
    if fallback_topic:
        topic_kw = extract_visual_keywords(fallback_topic, "")
        if topic_kw and topic_kw != "history archive":
            _add(" ".join(topic_kw.split()[:3]))

    # Tier 3: Single strongest concrete noun (len >= 4)
    for tok in re.findall(r"[A-Za-z]{4,}", f"{prompt} {narration_segment} {fallback_topic}"):
        if tok.lower() not in QUERY_STOPWORDS:
            _add(tok)
            if len(ordered) >= 8:
                break

    # Tier 4: Evergreen visual-journalism anchors so a real visual is ALWAYS found when online
    for offset in range(2):
        _add(EVERGREEN_VISUAL_ANCHORS[(scene_index + offset) % len(EVERGREEN_VISUAL_ANCHORS)])

    return ordered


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


def render_editorial_card_png(
    ffmpeg_bin: str,
    headline: str,
    subtitle: str = "",
    palette_idx: int = 0,
) -> bytes:
    """Render a clean 1080x1920 watermark-free dark-documentary graphic card via FFmpeg."""
    if shutil.which(ffmpeg_bin) is None:
        return build_minimal_png(1080, 1920)

    palettes = ("#161513", "#13171F", "#1A1816", "#14191D", "#191714")
    bg = palettes[palette_idx % len(palettes)]
    title_text = (headline or "DOCUMENTED RECORD").strip().upper()[:64]
    lines = textwrap.wrap(title_text, width=18)[:3] or ["EVIDENCE"]

    font_candidates = (
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    )
    font_file = next((f for f in font_candidates if Path(f).exists()), None)

    vf_parts = [
        "vignette=PI/5",
        "drawgrid=w=64:h=64:t=1:c=white@0.05",
        "drawbox=x=90:y=630:w=900:h=580:color=#20222A@0.72:t=fill",
        "drawbox=x=90:y=630:w=900:h=14:color=#FACC15@0.95:t=fill",
        "drawbox=x=120:y=1140:w=360:h=18:color=#FACC15@0.45:t=fill",
        "drawbox=x=120:y=1170:w=220:h=12:color=white@0.18:t=fill",
    ]
    if font_file:
        f_esc = font_file.replace(":", "\\:")
        start_y = 920 - int(len(lines) * 95 / 2)
        for i, line in enumerate(lines):
            vf_parts.append(
                f"drawtext=fontfile='{f_esc}':text='{_escape_drawtext(line)}':fontcolor=white:"
                f"fontsize=68:borderw=4:bordercolor=black:x=(w-text_w)/2:y={start_y + i * 95}"
            )
        if subtitle:
            wrapped_sub = textwrap.shorten(subtitle.strip().upper(), width=42, placeholder="...")
            sub = _escape_drawtext(wrapped_sub)
            vf_parts.append(
                f"drawtext=fontfile='{f_esc}':text='{sub}':fontcolor=#94a3b8:"
                f"fontsize=28:x=(w-text_w)/2:y=600"
            )

    with tempfile.TemporaryDirectory(prefix="ytbat_card_") as tmp:
        out_png = Path(tmp) / "card.png"
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={bg}:s=1080x1920:d=0.1",
                "-vf",
                ",".join(vf_parts),
                "-vframes",
                "1",
                str(out_png),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return out_png.read_bytes()


class FreeMediaProvider:
    """Zero-cost ($0) vertical stock video, archival photo, and editorial card resolver."""

    provider_name = "free_media"
    is_mock = False

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def _try_pexels(self, query: str, prefer_video: bool) -> FreeVisualResult | None:
        api_key = self.settings.pexels_api_key.strip()
        if not api_key:
            return None
        headers = {"Authorization": api_key, "User-Agent": "YouTubeAutomationStudio/0.1"}

        if prefer_video:
            resp = httpx.get(
                "https://api.pexels.com/videos/search",
                params={"query": query, "orientation": "portrait", "per_page": 3},
                headers=headers,
                timeout=12.0,
            )
            resp.raise_for_status()
            for vid in resp.json().get("videos", []):
                files = [f for f in vid.get("video_files", []) if f.get("file_type") == "video/mp4"]
                files.sort(key=lambda f: abs(int(f.get("height") or 0) - 1920))
                if files:
                    url = files[0]["link"]
                    dl = httpx.get(url, follow_redirects=True, timeout=25.0)
                    dl.raise_for_status()
                    if len(dl.content) > 8192:
                        creator = str((vid.get("user") or {}).get("name") or "Pexels Creator")
                        return FreeVisualResult(
                            media_bytes=dl.content,
                            asset_type="stock_video",
                            mime_type="video/mp4",
                            ext="mp4",
                            width=int(files[0].get("width") or 1080),
                            height=int(files[0].get("height") or 1920),
                            provider="pexels",
                            model="pexels-video-api",
                            source_type="explicitly_licensed",
                            licensor_name=creator,
                            license_name="Pexels Free Commercial License",
                            license_url=vid.get("url") or "https://www.pexels.com/license/",
                            attribution_required=False,
                            attribution_text=f"Video by {creator} via Pexels",
                        )

        resp = httpx.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "orientation": "portrait", "per_page": 3},
            headers=headers,
            timeout=12.0,
        )
        resp.raise_for_status()
        for photo in resp.json().get("photos", []):
            url = (photo.get("src") or {}).get("large2x") or (photo.get("src") or {}).get("large")
            if not url:
                continue
            dl = httpx.get(url, follow_redirects=True, timeout=20.0)
            dl.raise_for_status()
            if len(dl.content) > 8192:
                creator = str(photo.get("photographer") or "Pexels Photographer")
                return FreeVisualResult(
                    media_bytes=dl.content,
                    asset_type="scene_image",
                    mime_type="image/jpeg",
                    ext="jpg",
                    width=int(photo.get("width") or 1080),
                    height=int(photo.get("height") or 1920),
                    provider="pexels",
                    model="pexels-photo-api",
                    source_type="explicitly_licensed",
                    licensor_name=creator,
                    license_name="Pexels Free Commercial License",
                    license_url=photo.get("url") or "https://www.pexels.com/license/",
                    attribution_required=False,
                    attribution_text=f"Photo by {creator} via Pexels",
                )
        return None

    def _try_pixabay(self, query: str, prefer_video: bool) -> FreeVisualResult | None:
        api_key = self.settings.pixabay_api_key.strip()
        if not api_key:
            return None

        if prefer_video:
            resp = httpx.get(
                "https://pixabay.com/api/videos/",
                params={"key": api_key, "q": query, "per_page": 3, "safesearch": "true"},
                timeout=12.0,
            )
            resp.raise_for_status()
            for hit in resp.json().get("hits", []):
                vids = hit.get("videos") or {}
                chosen = vids.get("medium") or vids.get("large") or vids.get("small")
                if chosen and chosen.get("url"):
                    dl = httpx.get(chosen["url"], follow_redirects=True, timeout=25.0)
                    dl.raise_for_status()
                    if len(dl.content) > 8192:
                        return FreeVisualResult(
                            media_bytes=dl.content,
                            asset_type="stock_video",
                            mime_type="video/mp4",
                            ext="mp4",
                            width=int(chosen.get("width") or 1080),
                            height=int(chosen.get("height") or 1920),
                            provider="pixabay",
                            model="pixabay-video-api",
                            source_type="pixabay_licensed",
                            licensor_name=str(hit.get("user") or "Pixabay Contributor"),
                            license_name="Pixabay Content License",
                            license_url=hit.get("pageURL") or "https://pixabay.com/service/license-summary/",
                            attribution_required=False,
                            attribution_text=None,
                        )

        resp = httpx.get(
            "https://pixabay.com/api/",
            params={"key": api_key, "q": query, "per_page": 3, "safesearch": "true", "image_type": "photo"},
            timeout=12.0,
        )
        resp.raise_for_status()
        for hit in resp.json().get("hits", []):
            url = hit.get("largeImageURL") or hit.get("webformatURL")
            if not url:
                continue
            dl = httpx.get(url, follow_redirects=True, timeout=20.0)
            dl.raise_for_status()
            if len(dl.content) > 8192:
                return FreeVisualResult(
                    media_bytes=dl.content,
                    asset_type="scene_image",
                    mime_type="image/jpeg",
                    ext="jpg",
                    width=int(hit.get("imageWidth") or 1080),
                    height=int(hit.get("imageHeight") or 1920),
                    provider="pixabay",
                    model="pixabay-photo-api",
                    source_type="pixabay_licensed",
                    licensor_name=str(hit.get("user") or "Pixabay Contributor"),
                    license_name="Pixabay Content License",
                    license_url=hit.get("pageURL") or "https://pixabay.com/service/license-summary/",
                    attribution_required=False,
                    attribution_text=None,
                )
        return None

    def _try_wikimedia_video(
        self,
        queries: list[str],
        exclude_urls: set[str] | None = None,
    ) -> FreeVisualResult | None:
        """Fetch cleared public-domain / CC0 / CC-BY archival video clips from Wikimedia Commons."""
        excluded = exclude_urls or set()
        headers = {"User-Agent": WIKIMEDIA_USER_AGENT}

        for q in [qq.strip() for qq in queries if qq and qq.strip()][:3]:
            try:
                resp = httpx.get(
                    WIKIMEDIA_COMMONS_API,
                    params={
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": f"filetype:video {q}",
                        "gsrnamespace": 6,
                        "gsrlimit": 6,
                        "prop": "imageinfo",
                        "iiprop": "url|mime|size|extmetadata",
                        "format": "json",
                    },
                    headers=headers,
                    timeout=12.0,
                )
                resp.raise_for_status()
            except Exception:
                continue

            pages = resp.json().get("query", {}).get("pages", {}) or {}
            sorted_pages = sorted(pages.values(), key=lambda p: p.get("index", 999))
            for page in sorted_pages:
                infos = page.get("imageinfo") or []
                if not infos:
                    continue
                info = infos[0]
                mime = str(info.get("mime") or "").lower()
                if mime not in {"video/mp4", "video/webm", "video/ogg", "application/ogg"}:
                    continue
                title_clean = str(page.get("title", "")).replace("File:", "").rsplit(".", 1)[0][:80]
                if any(bad in title_clean.lower() for bad in ("screenshot", "screencast", "cursor", "tutorial", "wikipedia", "animation_of")):
                    continue
                width = int(info.get("width") or 0)
                height = int(info.get("height") or 0)
                size = int(info.get("size") or 0)
                if width < 640 or height < 360 or size < 80_000 or size > 18_000_000:
                    continue
                vid_url = str(info.get("url") or "")
                if not vid_url or vid_url in excluded:
                    continue

                meta = info.get("extmetadata") or {}
                lic_short = _strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
                lic_low = lic_short.lower()
                if not lic_low or NONCOMMERCIAL_LICENSE_RE.search(lic_low):
                    continue
                is_pd = ("public domain" in lic_low) or ("cc0" in lic_low) or lic_low.startswith("pd")
                is_cc_by = ("cc by" in lic_low) or ("cc-by" in lic_low)
                if not (is_pd or is_cc_by):
                    continue

                try:
                    dl = httpx.get(vid_url, follow_redirects=True, headers=headers, timeout=20.0)
                    dl.raise_for_status()
                except Exception:
                    continue
                if len(dl.content) < 40_000 or len(dl.content) > 20_000_000:
                    continue
                dl_mime = dl.headers.get("content-type", mime).split(";")[0].strip().lower()
                if "webm" in dl_mime or vid_url.lower().endswith(".webm"):
                    ext = "webm"
                elif "mp4" in dl_mime or vid_url.lower().endswith(".mp4"):
                    ext = "mp4"
                else:
                    ext = "ogv"

                artist = _strip_html((meta.get("Artist") or {}).get("value", ""))[:80] or "Wikimedia Commons Archive"
                lic_url = str((meta.get("LicenseUrl") or {}).get("value", "")) or str(info.get("descriptionurl") or "")

                if exclude_urls is not None:
                    exclude_urls.add(vid_url)

                return FreeVisualResult(
                    media_bytes=dl.content,
                    asset_type="stock_video",
                    mime_type=dl_mime if dl_mime != "application/octet-stream" else mime,
                    ext=ext,
                    width=width,
                    height=height,
                    provider="wikimedia_commons",
                    model="commons-archival-video",
                    source_type="public_domain" if is_pd else "explicitly_licensed",
                    licensor_name=artist,
                    license_name=lic_short or ("Public Domain" if is_pd else "CC-BY"),
                    license_url=lic_url or None,
                    attribution_required=not is_pd,
                    attribution_text=(
                        None if is_pd else f'"{title_clean}" by {artist} ({lic_short}, Wikimedia Commons)'
                    ),
                )
        return None

    def _try_wikimedia_commons(
        self,
        queries: list[str],
        exclude_urls: set[str] | None = None,
    ) -> FreeVisualResult | None:
        """Fetch real, commercially cleared archival photographs from Wikimedia Commons (zero API key)."""
        excluded = exclude_urls or set()
        headers = {"User-Agent": WIKIMEDIA_USER_AGENT}

        for q in [qq.strip() for qq in queries if qq and qq.strip()][:4]:
            try:
                resp = httpx.get(
                    WIKIMEDIA_COMMONS_API,
                    params={
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": q,
                        "gsrnamespace": 6,
                        "gsrlimit": 8,
                        "prop": "imageinfo",
                        "iiprop": "url|mime|size|extmetadata",
                        "iiurlwidth": 1280,
                        "format": "json",
                    },
                    headers=headers,
                    timeout=12.0,
                )
                resp.raise_for_status()
            except Exception:
                continue

            pages = resp.json().get("query", {}).get("pages", {})
            sorted_pages = sorted(pages.values(), key=lambda p: p.get("index", 999))
            for page in sorted_pages:
                infos = page.get("imageinfo") or []
                if not infos:
                    continue
                info = infos[0]
                mime = str(info.get("mime") or "").lower()
                if mime not in {"image/jpeg", "image/png", "image/webp"}:
                    continue
                width = int(info.get("width") or 0)
                height = int(info.get("height") or 0)
                if width < 480 or height < 360:
                    continue
                # Skip ultra-wide banners or tiny icons
                aspect = width / max(1, height)
                if aspect > 2.4 or aspect < 0.35:
                    continue

                img_url = str(info.get("thumburl") or info.get("url") or "")
                canonical_url = str(info.get("url") or img_url)
                if not img_url or canonical_url in excluded or img_url in excluded:
                    continue

                meta = info.get("extmetadata") or {}
                lic_short = _strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
                lic_low = lic_short.lower()
                if not lic_low or NONCOMMERCIAL_LICENSE_RE.search(lic_low):
                    continue
                is_pd = ("public domain" in lic_low) or ("cc0" in lic_low) or lic_low.startswith("pd")
                is_cc_by = ("cc by" in lic_low) or ("cc-by" in lic_low)
                if not (is_pd or is_cc_by):
                    continue

                try:
                    dl = httpx.get(img_url, follow_redirects=True, headers=headers, timeout=15.0)
                    dl.raise_for_status()
                except Exception:
                    continue
                dl_mime = dl.headers.get("content-type", mime).split(";")[0].strip().lower()
                if not dl_mime.startswith("image/") or len(dl.content) < 10240:
                    continue

                artist = _strip_html((meta.get("Artist") or {}).get("value", ""))[:80] or "Wikimedia Commons Contributor"
                title_clean = str(page.get("title", "")).replace("File:", "").rsplit(".", 1)[0][:80]
                lic_url = str((meta.get("LicenseUrl") or {}).get("value", "")) or str(info.get("descriptionurl") or "")
                ext = "png" if "png" in dl_mime else "jpg"

                if exclude_urls is not None:
                    exclude_urls.add(canonical_url)
                    exclude_urls.add(img_url)

                return FreeVisualResult(
                    media_bytes=dl.content,
                    asset_type="scene_image",
                    mime_type=dl_mime,
                    ext=ext,
                    width=int(info.get("thumbwidth") or width),
                    height=int(info.get("thumbheight") or height),
                    provider="wikimedia_commons",
                    model="commons-archival-photo",
                    source_type="public_domain" if is_pd else "explicitly_licensed",
                    licensor_name=artist,
                    license_name=lic_short or ("Public Domain" if is_pd else "CC-BY"),
                    license_url=lic_url or None,
                    attribution_required=not is_pd,
                    attribution_text=(
                        None if is_pd else f'"{title_clean}" by {artist} ({lic_short}, Wikimedia Commons)'
                    ),
                )
        return None

    def _try_openverse_images(self, query: str, exclude_urls: set[str] | None = None) -> FreeVisualResult | None:
        excluded = exclude_urls or set()
        headers = {"User-Agent": WIKIMEDIA_USER_AGENT}
        resp = httpx.get(
            "https://api.openverse.org/v1/images/",
            params={
                "q": query,
                "license": "cc0,by",
                "license_type": "commercial",
                "source": "wikimedia,rawpixel,stocksnap,smithsonian,nypl,clevelandmuseum,met",
                "page_size": 6,
            },
            headers=headers,
            timeout=12.0,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if not results and len(query.split()) > 2:
            resp = httpx.get(
                "https://api.openverse.org/v1/images/",
                params={
                    "q": " ".join(query.split()[:2]),
                    "license": "cc0,by",
                    "license_type": "commercial",
                    "source": "wikimedia,rawpixel,stocksnap,smithsonian,nypl,clevelandmuseum,met",
                    "page_size": 6,
                },
                headers=headers,
                timeout=12.0,
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
        for item in results:
            lic = str(item.get("license", "")).lower()
            if lic not in {"cc0", "by"}:
                continue
            img_url = str(item.get("url") or "")
            if not img_url or img_url.lower().endswith(".svg") or img_url in excluded:
                continue
            try:
                dl = httpx.get(
                    img_url,
                    follow_redirects=True,
                    headers=headers,
                    timeout=15.0,
                )
                dl.raise_for_status()
            except Exception:
                continue
            mime = dl.headers.get("content-type", "image/jpeg").split(";")[0].strip().lower()
            if not mime.startswith("image/") or "svg" in mime or len(dl.content) < 8192:
                continue
            ext = "png" if "png" in mime else "jpg"
            creator = str(item.get("creator") or "Openverse Creator")
            is_cc0 = lic == "cc0"
            if exclude_urls is not None:
                exclude_urls.add(img_url)
            return FreeVisualResult(
                media_bytes=dl.content,
                asset_type="scene_image",
                mime_type=mime,
                ext=ext,
                width=int(item.get("width") or 1080),
                height=int(item.get("height") or 1920),
                provider="openverse",
                model=str(item.get("source") or "openverse-images"),
                source_type="public_domain" if is_cc0 else "explicitly_licensed",
                licensor_name=creator,
                license_name="CC0-1.0" if is_cc0 else f"CC-BY-{item.get('license_version', '4.0')}".rstrip("-"),
                license_url=item.get("license_url") or item.get("foreign_landing_url"),
                attribution_required=not is_cc0,
                attribution_text=(
                    None
                    if is_cc0
                    else (item.get("attribution") or f'"{item.get("title", "Image")}" by {creator} (CC-BY)')
                ),
            )
        return None

    def _search_nasa_candidates(
        self,
        query: str,
        media_type: str = "video",
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """Query NASA Image and Video Library (public-domain US Gov media, zero API key)."""
        headers = {"User-Agent": WIKIMEDIA_USER_AGENT}
        results: list[dict[str, Any]] = []
        try:
            resp = httpx.get(
                f"{NASA_IMAGES_API}/search",
                params={"q": query, "media_type": media_type, "page": 1},
                headers=headers,
                timeout=10.0,
            )
            resp.raise_for_status()
        except Exception:
            return results

        items = (resp.json().get("collection") or {}).get("items") or []
        for item in items:
            if len(results) >= limit:
                break
            data_list = item.get("data") or []
            if not data_list:
                continue
            meta = data_list[0]
            nasa_id = str(meta.get("nasa_id") or "").strip()
            if not nasa_id:
                continue
            secondary = str(meta.get("secondary_creator") or "")
            if NONCOMMERCIAL_LICENSE_RE.search(secondary.lower()):
                continue

            links = item.get("links") or []
            preview_url = next((str(l.get("href") or "") for l in links if l.get("rel") == "preview" and l.get("href")), "")

            try:
                manifest = httpx.get(f"{NASA_IMAGES_API}/asset/{nasa_id}", headers=headers, timeout=10.0)
                manifest.raise_for_status()
                hrefs = [
                    str(it.get("href") or "")
                    for it in ((manifest.json().get("collection") or {}).get("items") or [])
                    if it.get("href")
                ]
            except Exception:
                continue

            dl_url = ""
            if media_type == "video":
                mp4s = [h for h in hrefs if h.lower().endswith(".mp4")]
                for suffix in ("~medium.mp4", "~small.mp4", "~mobile.mp4", ".mp4"):
                    hit = next((h for h in mp4s if h.lower().endswith(suffix)), "")
                    if hit:
                        dl_url = hit
                        break
            else:
                imgs = [h for h in hrefs if any(h.lower().endswith(e) for e in (".jpg", ".jpeg", ".png"))]
                for suffix in ("~medium.jpg", "~small.jpg", "~large.jpg", ".jpg", ".png"):
                    hit = next((h for h in imgs if h.lower().endswith(suffix)), "")
                    if hit:
                        dl_url = hit
                        break

            if not dl_url:
                continue

            title = str(meta.get("title") or query)[:90]
            results.append(
                {
                    "id": f"nasa_{media_type[0]}_{nasa_id}",
                    "title": title,
                    "preview_url": preview_url or dl_url,
                    "download_url": dl_url,
                    "asset_type": "stock_video" if media_type == "video" else "scene_image",
                    "mime_type": "video/mp4" if media_type == "video" else ("image/png" if dl_url.lower().endswith(".png") else "image/jpeg"),
                    "width": 1280 if media_type == "video" else 1080,
                    "height": 720 if media_type == "video" else 1080,
                    "provider": "nasa_library",
                    "source_type": "public_domain",
                    "licensor_name": "NASA Image and Video Library",
                    "license_name": "NASA Public Domain Media Usage",
                    "license_url": "https://www.nasa.gov/multimedia/guidelines/index.html",
                    "attribution_required": False,
                    "attribution_text": f'"{title}" (Courtesy NASA)',
                }
            )
        return results

    def _search_internet_archive_candidates(
        self,
        query: str,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """Query Internet Archive public-domain / CC0 / CC-BY short MP4 video clips (zero API key)."""
        headers = {"User-Agent": WIKIMEDIA_USER_AGENT}
        results: list[dict[str, Any]] = []
        safe_q = re.sub(r'["\\():]', " ", query).strip() or "documentary"
        lucene_q = (
            f"({safe_q}) AND mediatype:movies AND format:MPEG4 "
            "AND licenseurl:(*publicdomain* OR *creativecommons.org/publicdomain* OR *creativecommons.org/licenses/by/*)"
        )
        try:
            resp = httpx.get(
                ARCHIVE_SEARCH_API,
                params={
                    "q": lucene_q,
                    "fl[]": ["identifier", "title", "creator", "licenseurl"],
                    "rows": 6,
                    "page": 1,
                    "output": "json",
                },
                headers=headers,
                timeout=10.0,
            )
            resp.raise_for_status()
        except Exception:
            return results

        docs = (resp.json().get("response") or {}).get("docs") or []
        for doc in docs:
            if len(results) >= limit:
                break
            identifier = str(doc.get("identifier") or "").strip()
            lic_url = str(doc.get("licenseurl") or "").strip()
            lic_low = lic_url.lower()
            if not identifier or not lic_low or NONCOMMERCIAL_LICENSE_RE.search(lic_low):
                continue
            is_pd = ("publicdomain" in lic_low) or ("/zero/" in lic_low)
            is_cc_by = "/licenses/by/" in lic_low
            if not (is_pd or is_cc_by):
                continue

            try:
                files_resp = httpx.get(f"{ARCHIVE_METADATA_API}/{identifier}/files", headers=headers, timeout=10.0)
                files_resp.raise_for_status()
                file_rows = files_resp.json().get("result") or []
            except Exception:
                continue

            chosen_name = ""
            chosen_size = 0
            for f in file_rows:
                fname = str(f.get("name") or "")
                fmt = str(f.get("format") or "").lower()
                if not fname.lower().endswith(".mp4") and "mpeg4" not in fmt:
                    continue
                try:
                    sz = int(f.get("size") or 0)
                except (TypeError, ValueError):
                    sz = 0
                if sz < 40_000 or sz > 20_000_000:
                    continue
                if not chosen_name or sz < chosen_size:
                    chosen_name = fname
                    chosen_size = sz

            if not chosen_name:
                continue

            dl_url = f"https://archive.org/download/{identifier}/{chosen_name}"
            title = str(doc.get("title") or identifier)[:90]
            creator_raw = doc.get("creator")
            creator = str(creator_raw[0] if isinstance(creator_raw, list) and creator_raw else creator_raw or "Internet Archive Contributor")[:80]

            results.append(
                {
                    "id": f"ia_{identifier}",
                    "title": title,
                    "preview_url": f"https://archive.org/services/img/{identifier}",
                    "download_url": dl_url,
                    "asset_type": "stock_video",
                    "mime_type": "video/mp4",
                    "width": 1280,
                    "height": 720,
                    "provider": "internet_archive",
                    "source_type": "public_domain" if is_pd else "explicitly_licensed",
                    "licensor_name": creator,
                    "license_name": "Public Domain / CC0" if is_pd else "Creative Commons Attribution",
                    "license_url": lic_url,
                    "attribution_required": not is_pd,
                    "attribution_text": None if is_pd else f'"{title}" by {creator} via Internet Archive',
                }
            )
        return results

    def _download_from_candidates(
        self,
        candidates: list[dict[str, Any]],
        exclude_urls: set[str] | None = None,
        model_label: str = "archive-api",
    ) -> FreeVisualResult | None:
        excluded = exclude_urls or set()
        for cand in candidates:
            dl_url = str(cand.get("download_url") or "")
            if not dl_url or dl_url in excluded:
                continue
            try:
                res = self.fetch_candidate_by_metadata(cand)
            except Exception:
                continue
            if exclude_urls is not None:
                exclude_urls.add(dl_url)
            return FreeVisualResult(
                media_bytes=res.media_bytes,
                asset_type=res.asset_type,
                mime_type=res.mime_type,
                ext=res.ext,
                width=res.width,
                height=res.height,
                provider=res.provider,
                model=model_label,
                source_type=res.source_type,
                licensor_name=res.licensor_name,
                license_name=res.license_name,
                license_url=res.license_url,
                attribution_required=res.attribution_required,
                attribution_text=res.attribution_text,
            )
        return None

    def _try_nasa_video(self, queries: list[str], exclude_urls: set[str] | None = None) -> FreeVisualResult | None:
        for q in [qq.strip() for qq in queries if qq and qq.strip()][:2]:
            cands = self._search_nasa_candidates(q, media_type="video", limit=3)
            hit = self._download_from_candidates(cands, exclude_urls=exclude_urls, model_label="nasa-video-api")
            if hit is not None:
                return hit
        return None

    def _try_nasa_images(self, queries: list[str], exclude_urls: set[str] | None = None) -> FreeVisualResult | None:
        for q in [qq.strip() for qq in queries if qq and qq.strip()][:2]:
            cands = self._search_nasa_candidates(q, media_type="image", limit=3)
            hit = self._download_from_candidates(cands, exclude_urls=exclude_urls, model_label="nasa-image-api")
            if hit is not None:
                return hit
        return None

    def _try_internet_archive_video(self, queries: list[str], exclude_urls: set[str] | None = None) -> FreeVisualResult | None:
        for q in [qq.strip() for qq in queries if qq and qq.strip()][:2]:
            cands = self._search_internet_archive_candidates(q, limit=3)
            hit = self._download_from_candidates(cands, exclude_urls=exclude_urls, model_label="archive-org-movies")
            if hit is not None:
                return hit
        return None

    def fetch_visual_for_scene(
        self,
        prompt: str,
        visual_type: str,
        headline: str = "",
        fallback_topic: str = "",
        scene_index: int = 0,
        entity_queries: list[str] | None = None,
        exclude_urls: set[str] | None = None,
        narration_segment: str = "",
    ) -> FreeVisualResult:
        """Resolve real commercial-use media at $0 with 4-tier query escalation so scenes never stay blank."""
        queries = build_escalating_queries(
            prompt=prompt,
            narration_segment=narration_segment,
            fallback_topic=fallback_topic,
            entity_queries=entity_queries,
            scene_index=scene_index,
        )
        primary_query = queries[0] if queries else "history archive"
        prefer_video = visual_type in {"ai_video", "licensed_stock"} or (scene_index % 2 == 0)

        fetchers = [
            lambda: self._try_pexels(primary_query, prefer_video=prefer_video),
            lambda: self._try_pixabay(primary_query, prefer_video=prefer_video),
        ]
        if prefer_video:
            fetchers.extend(
                [
                    lambda: self._try_wikimedia_video(queries[:4], exclude_urls=exclude_urls),
                    lambda: self._try_nasa_video(queries[:3], exclude_urls=exclude_urls),
                    lambda: self._try_internet_archive_video(queries[:3], exclude_urls=exclude_urls),
                ]
            )
        fetchers.extend(
            [
                lambda: self._try_wikimedia_commons(queries[:5], exclude_urls=exclude_urls),
                lambda: self._try_nasa_images(queries[:4], exclude_urls=exclude_urls),
                lambda: self._try_openverse_images(primary_query, exclude_urls=exclude_urls),
                # Final online escalation tier: evergreen visual-journalism anchors so scene is never text-only
                lambda: self._try_wikimedia_commons(queries[-2:], exclude_urls=exclude_urls),
                lambda: self._try_openverse_images(queries[-1], exclude_urls=exclude_urls),
            ]
        )

        for fetcher in fetchers:
            try:
                res = fetcher()
                if res is not None:
                    return res
            except Exception:
                continue

        # Offline-only absolute last resort: styled editorial grid card (never leaks internal LLM directives)
        card_png = render_editorial_card_png(
            ffmpeg_bin=self.settings.ffmpeg_bin,
            headline=headline or primary_query.upper(),
            subtitle=fallback_topic,
            palette_idx=scene_index,
        )
        return FreeVisualResult(
            media_bytes=card_png,
            asset_type="scene_image",
            mime_type="image/png",
            ext="png",
            width=1080,
            height=1920,
            provider="ffmpeg_editorial",
            model="editorial-card-1080x1920",
            source_type="channel_owned",
            licensor_name="channel_editorial_card",
            license_name="Generated channel-owned 1080x1920 motion graphic card",
            license_url=None,
            attribution_required=False,
            attribution_text=None,
        )

    def search_visual_candidates(
        self,
        query: str,
        visual_type: str = "licensed_stock",
        limit: int = 6,
    ) -> list[dict[str, Any]]:
        """Search up to N previewable commercial-use stock/archive visual candidates without downloading full binaries."""
        clean_q = extract_visual_keywords(query, query) or query.strip() or "documentary"
        candidates: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        headers = {"User-Agent": WIKIMEDIA_USER_AGENT}

        # 1) Pexels Photos/Videos (when configured)
        pexels_key = self.settings.pexels_api_key.strip()
        if pexels_key and len(candidates) < limit:
            try:
                if visual_type in {"ai_video", "licensed_stock"}:
                    r_vid = httpx.get(
                        "https://api.pexels.com/videos/search",
                        params={"query": clean_q, "orientation": "portrait", "per_page": 3},
                        headers={"Authorization": pexels_key},
                        timeout=10.0,
                    )
                    if r_vid.status_code == 200:
                        for vid in r_vid.json().get("videos", []):
                            files = [f for f in vid.get("video_files", []) if f.get("file_type") == "video/mp4"]
                            files.sort(key=lambda f: abs(int(f.get("height") or 0) - 1920))
                            if files and files[0].get("link") and files[0]["link"] not in seen_urls:
                                dl_url = files[0]["link"]
                                seen_urls.add(dl_url)
                                creator = str((vid.get("user") or {}).get("name") or "Pexels Creator")
                                candidates.append(
                                    {
                                        "id": f"pexels_v_{vid.get('id', len(candidates))}",
                                        "title": f"Pexels Video: {clean_q}",
                                        "preview_url": vid.get("image") or dl_url,
                                        "download_url": dl_url,
                                        "asset_type": "stock_video",
                                        "mime_type": "video/mp4",
                                        "width": int(files[0].get("width") or 1080),
                                        "height": int(files[0].get("height") or 1920),
                                        "provider": "pexels",
                                        "source_type": "explicitly_licensed",
                                        "licensor_name": creator,
                                        "license_name": "Pexels Free Commercial License",
                                        "license_url": vid.get("url") or "https://www.pexels.com/license/",
                                        "attribution_required": False,
                                        "attribution_text": f"Video by {creator} via Pexels",
                                    }
                                )
                r_img = httpx.get(
                    "https://api.pexels.com/v1/search",
                    params={"query": clean_q, "orientation": "portrait", "per_page": 3},
                    headers={"Authorization": pexels_key},
                    timeout=10.0,
                )
                if r_img.status_code == 200:
                    for photo in r_img.json().get("photos", []):
                        dl_url = (photo.get("src") or {}).get("large2x") or (photo.get("src") or {}).get("large")
                        prev_url = (photo.get("src") or {}).get("medium") or dl_url
                        if dl_url and dl_url not in seen_urls:
                            seen_urls.add(dl_url)
                            creator = str(photo.get("photographer") or "Pexels Photographer")
                            candidates.append(
                                {
                                    "id": f"pexels_i_{photo.get('id', len(candidates))}",
                                    "title": str(photo.get("alt") or f"Pexels: {clean_q}")[:90],
                                    "preview_url": prev_url,
                                    "download_url": dl_url,
                                    "asset_type": "scene_image",
                                    "mime_type": "image/jpeg",
                                    "width": int(photo.get("width") or 1080),
                                    "height": int(photo.get("height") or 1920),
                                    "provider": "pexels",
                                    "source_type": "explicitly_licensed",
                                    "licensor_name": creator,
                                    "license_name": "Pexels Free Commercial License",
                                    "license_url": photo.get("url") or "https://www.pexels.com/license/",
                                    "attribution_required": False,
                                    "attribution_text": f"Photo by {creator} via Pexels",
                                }
                            )
            except Exception:
                pass

        # 2) Wikimedia Commons (zero API key archival photos & videos)
        if len(candidates) < limit:
            try:
                resp = httpx.get(
                    WIKIMEDIA_COMMONS_API,
                    params={
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": clean_q,
                        "gsrnamespace": 6,
                        "gsrlimit": 10,
                        "prop": "imageinfo",
                        "iiprop": "url|mime|size|extmetadata",
                        "iiurlwidth": 960,
                        "format": "json",
                    },
                    headers=headers,
                    timeout=10.0,
                )
                if resp.status_code == 200:
                    pages = resp.json().get("query", {}).get("pages", {}) or {}
                    for page in sorted(pages.values(), key=lambda p: p.get("index", 999)):
                        if len(candidates) >= limit:
                            break
                        infos = page.get("imageinfo") or []
                        if not infos:
                            continue
                        info = infos[0]
                        mime = str(info.get("mime") or "").lower()
                        if mime not in {"image/jpeg", "image/png", "image/webp"}:
                            continue
                        width = int(info.get("width") or 0)
                        height = int(info.get("height") or 0)
                        if width < 480 or height < 360 or (width / max(1, height)) > 2.4:
                            continue
                        meta = info.get("extmetadata") or {}
                        lic_short = _strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
                        lic_low = lic_short.lower()
                        if not lic_low or NONCOMMERCIAL_LICENSE_RE.search(lic_low):
                            continue
                        is_pd = ("public domain" in lic_low) or ("cc0" in lic_low) or lic_low.startswith("pd")
                        is_cc_by = ("cc by" in lic_low) or ("cc-by" in lic_low)
                        if not (is_pd or is_cc_by):
                            continue
                        dl_url = str(info.get("thumburl") or info.get("url") or "")
                        if not dl_url or dl_url in seen_urls:
                            continue
                        seen_urls.add(dl_url)
                        artist = _strip_html((meta.get("Artist") or {}).get("value", ""))[:80] or "Wikimedia Commons"
                        title_clean = str(page.get("title", "")).replace("File:", "").rsplit(".", 1)[0][:80]
                        lic_url = str((meta.get("LicenseUrl") or {}).get("value", "")) or str(info.get("descriptionurl") or "")
                        candidates.append(
                            {
                                "id": f"wm_{page.get('pageid', len(candidates))}",
                                "title": title_clean or clean_q,
                                "preview_url": dl_url,
                                "download_url": dl_url,
                                "asset_type": "scene_image",
                                "mime_type": mime,
                                "width": int(info.get("thumbwidth") or width),
                                "height": int(info.get("thumbheight") or height),
                                "provider": "wikimedia_commons",
                                "source_type": "public_domain" if is_pd else "explicitly_licensed",
                                "licensor_name": artist,
                                "license_name": lic_short or ("Public Domain" if is_pd else "CC-BY"),
                                "license_url": lic_url or None,
                                "attribution_required": not is_pd,
                                "attribution_text": (
                                    None if is_pd else f'"{title_clean}" by {artist} ({lic_short}, Wikimedia Commons)'
                                ),
                            }
                        )
            except Exception:
                pass

        # 3) NASA Video & Image Library (zero API key public domain)
        if len(candidates) < limit:
            for mtype in (("video", "image") if visual_type in {"ai_video", "licensed_stock"} else ("image",)):
                if len(candidates) >= limit:
                    break
                for cand in self._search_nasa_candidates(clean_q, media_type=mtype, limit=3):
                    if len(candidates) >= limit:
                        break
                    if cand["download_url"] not in seen_urls:
                        seen_urls.add(cand["download_url"])
                        candidates.append(cand)

        # 4) Internet Archive Public Domain & CC0/CC-BY short clips (zero API key)
        if len(candidates) < limit and visual_type in {"ai_video", "licensed_stock"}:
            for cand in self._search_internet_archive_candidates(clean_q, limit=3):
                if len(candidates) >= limit:
                    break
                if cand["download_url"] not in seen_urls:
                    seen_urls.add(cand["download_url"])
                    candidates.append(cand)

        # 5) Openverse CC0 / CC-BY fallback
        if len(candidates) < limit:
            try:
                ov = httpx.get(
                    "https://api.openverse.org/v1/images/",
                    params={
                        "q": clean_q,
                        "license": "cc0,by",
                        "license_type": "commercial",
                        "source": "wikimedia,rawpixel,stocksnap,smithsonian,nypl,clevelandmuseum,met",
                        "page_size": 8,
                    },
                    headers=headers,
                    timeout=10.0,
                )
                if ov.status_code == 200:
                    for item in ov.json().get("results", []):
                        if len(candidates) >= limit:
                            break
                        lic = str(item.get("license", "")).lower()
                        dl_url = str(item.get("url") or "")
                        if lic not in {"cc0", "by"} or not dl_url or dl_url.lower().endswith(".svg") or dl_url in seen_urls:
                            continue
                        seen_urls.add(dl_url)
                        creator = str(item.get("creator") or "Openverse Creator")
                        is_cc0 = lic == "cc0"
                        candidates.append(
                            {
                                "id": f"ov_{item.get('id', len(candidates))}",
                                "title": str(item.get("title") or clean_q)[:80],
                                "preview_url": str(item.get("thumbnail") or dl_url),
                                "download_url": dl_url,
                                "asset_type": "scene_image",
                                "mime_type": "image/jpeg",
                                "width": int(item.get("width") or 1080),
                                "height": int(item.get("height") or 1920),
                                "provider": "openverse",
                                "source_type": "public_domain" if is_cc0 else "explicitly_licensed",
                                "licensor_name": creator,
                                "license_name": "CC0-1.0" if is_cc0 else f"CC-BY-{item.get('license_version', '4.0')}".rstrip("-"),
                                "license_url": item.get("license_url") or item.get("foreign_landing_url"),
                                "attribution_required": not is_cc0,
                                "attribution_text": (
                                    None
                                    if is_cc0
                                    else (item.get("attribution") or f'"{item.get("title", "Image")}" by {creator} (CC-BY)')
                                ),
                            }
                        )
            except Exception:
                pass

        return candidates[:limit]

    def fetch_candidate_by_metadata(self, candidate: dict[str, Any]) -> FreeVisualResult:
        """Download and verify a user-selected candidate visual asset with licensing enforcement."""
        lic_low = str(candidate.get("license_name") or "").lower()
        if NONCOMMERCIAL_LICENSE_RE.search(lic_low):
            raise RuntimeError("Candidate uses a non-commercial or no-derivatives license and cannot be monetized.")
        dl_url = str(candidate.get("download_url") or "")
        if not dl_url:
            raise RuntimeError("Candidate missing download_url.")

        headers = {"User-Agent": WIKIMEDIA_USER_AGENT}
        dl = httpx.get(dl_url, follow_redirects=True, headers=headers, timeout=25.0)
        dl.raise_for_status()
        raw_bytes = dl.content
        mime = dl.headers.get("content-type", str(candidate.get("mime_type") or "image/jpeg")).split(";")[0].strip().lower()
        is_video = mime.startswith("video/") or str(candidate.get("asset_type")) == "stock_video"
        min_bytes = 20_000 if is_video else 4_096
        if len(raw_bytes) < min_bytes:
            raise RuntimeError("Downloaded candidate media was too small or invalid.")
        ext = "mp4" if is_video else ("png" if "png" in mime else "jpg")
        return FreeVisualResult(
            media_bytes=raw_bytes,
            asset_type="stock_video" if is_video else "scene_image",
            mime_type=mime,
            ext=ext,
            width=int(candidate.get("width") or 1080),
            height=int(candidate.get("height") or 1920),
            provider=str(candidate.get("provider") or "openverse"),
            model="owner-candidate-swap",
            source_type=str(candidate.get("source_type") or "explicitly_licensed"),
            licensor_name=str(candidate.get("licensor_name") or "Contributor"),
            license_name=str(candidate.get("license_name") or "Commercial Free License"),
            license_url=candidate.get("license_url"),
            attribution_required=bool(candidate.get("attribution_required", False)),
            attribution_text=candidate.get("attribution_text"),
        )
