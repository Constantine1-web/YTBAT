"""Zero-cost ($0, zero credit card) visual media provider for YouTube Shorts.

Resolution chain:
  1. Pexels API (if PEXELS_API_KEY configured — free, commercial use, vertical HD MP4 + photos)
  2. Pixabay API (if PIXABAY_API_KEY configured — free, commercial use, MP4 + illustrations)
  3. Wikimedia Commons + Openverse Image API (zero API key required — archival photos & CC0/CC-BY imagery)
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
}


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


def _escape_drawtext(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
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

    palettes = ("#090d16", "#0f172a", "#141021", "#0c1821", "#161210")
    bg = palettes[palette_idx % len(palettes)]
    title_text = (headline or "DECLASSIFIED BRIEF").strip().upper()[:64]
    lines = textwrap.wrap(title_text, width=18)[:3] or ["EVIDENCE"]

    font_candidates = (
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    )
    font_file = next((f for f in font_candidates if Path(f).exists()), None)

    vf_parts = [
        "vignette=PI/4",
        "drawgrid=w=90:h=90:t=1:c=white@0.04",
        "drawbox=x=90:y=660:w=900:h=520:color=#1e293b@0.55:t=fill",
        "drawbox=x=90:y=660:w=10:h=520:color=#ef4444@0.90:t=fill",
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
            sub = _escape_drawtext(subtitle.strip()[:44].upper())
            vf_parts.append(
                f"drawtext=fontfile='{f_esc}':text='{sub}':fontcolor=#94a3b8:"
                f"fontsize=30:x=(w-text_w)/2:y=600"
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

    def _try_openverse_images(self, query: str) -> FreeVisualResult | None:
        headers = {"User-Agent": "YouTubeAutomationStudio/0.1 (https://github.com/Constantine1-web/YTBAT; python-httpx)"}
        resp = httpx.get(
            "https://api.openverse.org/v1/images/",
            params={"q": query, "license": "cc0,by", "license_type": "commercial", "page_size": 5},
            headers=headers,
            timeout=12.0,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if not results and len(query.split()) > 2:
            resp = httpx.get(
                "https://api.openverse.org/v1/images/",
                params={"q": " ".join(query.split()[:2]), "license": "cc0,by", "license_type": "commercial", "page_size": 5},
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
            if not img_url or img_url.lower().endswith(".svg"):
                continue
            try:
                dl = httpx.get(
                    img_url,
                    follow_redirects=True,
                    headers={"User-Agent": "YouTubeAutomationStudio/0.1"},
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

    def fetch_visual_for_scene(
        self,
        prompt: str,
        visual_type: str,
        headline: str = "",
        fallback_topic: str = "",
        scene_index: int = 0,
    ) -> FreeVisualResult:
        """Resolve real commercial-use media at $0 cost, falling back to an editorial motion card."""
        query = extract_visual_keywords(prompt, fallback_topic)
        prefer_video = visual_type in {"ai_video", "licensed_stock"}

        for fetcher in (
            lambda q: self._try_pexels(q, prefer_video=prefer_video),
            lambda q: self._try_pixabay(q, prefer_video=prefer_video),
            lambda q: self._try_openverse_images(q),
        ):
            try:
                res = fetcher(query)
                if res is not None:
                    return res
            except Exception:
                continue

        # Guaranteed watermark-free 1080x1920 documentary card fallback (Ken Burns animated by EditingWorker)
        card_png = render_editorial_card_png(
            ffmpeg_bin=self.settings.ffmpeg_bin,
            headline=headline or query.upper(),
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
