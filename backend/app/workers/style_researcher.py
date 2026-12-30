"""Zero-cost live online video-style & editing research worker (Wikipedia, YouTube Public Search, Google News RSS)."""

from __future__ import annotations

from html import unescape
import json
import logging
import re
from typing import Any
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import httpx

logger = logging.getLogger("ytbat.style_researcher")

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def _clean_text(raw: str) -> str:
    txt = unescape(re.sub(r"<[^>]+>", " ", raw or ""))
    return re.sub(r"\s+", " ", txt).strip()


def _extract_yt_initial_videos(html_text: str, limit: int = 4) -> list[dict[str, Any]]:
    """Extract real video titles, channels, lengths, and snippets from YouTube's public ytInitialData payload."""
    m = re.search(r"(?:var\s+)?ytInitialData\s*=\s*\{", html_text)
    if not m:
        return []
    start_idx = m.end() - 1
    try:
        data, _ = json.JSONDecoder().raw_decode(html_text, start_idx)
    except Exception:
        return []

    videos: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def _walk(node: Any) -> None:
        if len(videos) >= limit:
            return
        if isinstance(node, dict):
            vr = node.get("videoRenderer")
            if isinstance(vr, dict):
                vid_id = str(vr.get("videoId") or "").strip()
                if vid_id and vid_id not in seen_ids:
                    title_runs = ((vr.get("title") or {}).get("runs") or [])
                    title = "".join(str(r.get("text") or "") for r in title_runs).strip()
                    owner_runs = ((vr.get("ownerText") or {}).get("runs") or [])
                    channel_title = "".join(str(r.get("text") or "") for r in owner_runs).strip() or "YouTube Creator"
                    length_txt = str((vr.get("lengthText") or {}).get("simpleText") or "").strip()
                    snip_parts: list[str] = []
                    for ds in vr.get("detailedMetadataSnippets") or []:
                        runs = ((ds.get("snippetText") or {}).get("runs") or [])
                        snip_parts.append("".join(str(r.get("text") or "") for r in runs))
                    snippet = _clean_text(" ".join(snip_parts))
                    if title:
                        seen_ids.add(vid_id)
                        videos.append(
                            {
                                "title": title[:160],
                                "url": f"https://www.youtube.com/watch?v={vid_id}",
                                "source": "YouTube Reference",
                                "channel": channel_title[:80],
                                "duration": length_txt,
                                "snippet": (snippet or f"By {channel_title} ({length_txt or 'video'})")[:380],
                            }
                        )
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(data)
    return videos


class VideoStyleResearcher:
    """Researches a requested creator, editing aesthetic, or video style online before synthesizing a style blueprint."""

    def __init__(self, use_mock: bool = False):
        self.use_mock = use_mock

    def research(
        self,
        *,
        style_query: str,
        niche: str = "",
        description: str = "",
        limit_per_source: int = 3,
    ) -> dict[str, Any]:
        """Gather real reference context from Wikipedia, YouTube public search, and Google News RSS."""
        raw_style = (style_query or niche or "Editorial Shorts").strip()
        clean_style = re.sub(r"\s+", " ", raw_style)

        if self.use_mock:
            return {
                "query": clean_style,
                "sources": [
                    {
                        "title": f"Visual Editing Style Breakdown: {clean_style[:60]}",
                        "url": "https://en.wikipedia.org/wiki/Motion_graphics",
                        "source": "Wikipedia",
                        "snippet": f"Editorial motion design study for {clean_style}: layered vector graphics, synchronized narration, kinetic callouts, and fast 3-4s visual beats.",
                    },
                    {
                        "title": f"How Top Channels Edit {clean_style[:45]} Videos",
                        "url": "https://www.youtube.com/watch?v=mockStyleRef1",
                        "source": "YouTube Reference",
                        "channel": "Editing Breakdown Lab",
                        "duration": "0:54",
                        "snippet": f"Focuses on clean layered animations, cohesive color palettes, and crisp hook pacing in {clean_style}.",
                    },
                ],
                "summary_text": (
                    f"Mock online style research for '{clean_style}': layered motion-graphics scenes, "
                    "synchronized transitions, cohesive palette, and crisp hooks."
                ),
            }

        sources: list[dict[str, Any]] = []
        seen_urls: set[str] = set()

        def _add_source(item: dict[str, Any]) -> None:
            url = str(item.get("url") or "").strip()
            if not url or url in seen_urls or not item.get("title"):
                return
            seen_urls.add(url)
            sources.append(item)

        # Build focused search queries: remove trailing buzzwords so Wikipedia finds exact studio/creator/style pages
        entity_q = re.sub(
            r"\b(style|editing|animation|videos?|shorts?|reels?|format|look|type)\b",
            " ",
            clean_style,
            flags=re.IGNORECASE,
        )
        entity_q = re.sub(r"\s+", " ", entity_q).strip() or clean_style

        # 1) Wikipedia encyclopedic lookup for creator/studio/aesthetic background
        for wq in dict.fromkeys([entity_q[:80], clean_style[:80]]):
            if not wq:
                continue
            try:
                resp = httpx.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": wq,
                        "gsrlimit": limit_per_source,
                        "prop": "extracts|info",
                        "inprop": "url",
                        "exintro": 1,
                        "explaintext": 1,
                        "exchars": 1100,
                        "format": "json",
                    },
                    headers={"User-Agent": "YouTubeAutomationStudio/0.4 (https://github.com/Constantine1-web/YTBAT)"},
                    timeout=8.0,
                )
                if resp.status_code == 200:
                    pages = (resp.json().get("query") or {}).get("pages") or {}
                    for page in sorted(pages.values(), key=lambda p: p.get("index", 999)):
                        title = str(page.get("title") or "").strip()
                        extract = _clean_text(str(page.get("extract") or ""))
                        url = str(page.get("fullurl") or f"https://en.wikipedia.org/wiki/{quote_plus(title)}")
                        if title and extract:
                            _add_source(
                                {
                                    "title": title[:140],
                                    "url": url,
                                    "source": "Wikipedia",
                                    "snippet": extract[:500],
                                }
                            )
                if any(s["source"] == "Wikipedia" for s in sources):
                    break
            except Exception as exc:
                logger.debug("Style Wikipedia lookup skipped for '%s': %s", wq, exc)

        # 2) YouTube public search for real editing breakdowns & reference videos matching that style
        yt_query = f"{clean_style} video editing style animation breakdown"
        if "short" not in yt_query.lower():
            yt_query = f"{clean_style} editing style motion graphics"
        try:
            r_yt = httpx.get(
                "https://www.youtube.com/results",
                params={"search_query": yt_query[:120]},
                headers=DEFAULT_HEADERS,
                follow_redirects=True,
                timeout=10.0,
            )
            if r_yt.status_code == 200 and r_yt.text:
                for vid in _extract_yt_initial_videos(r_yt.text, limit=limit_per_source + 1):
                    _add_source(vid)
        except Exception as exc:
            logger.debug("YouTube public style search skipped for '%s': %s", clean_style, exc)

        # 3) Google News RSS for design/editing analysis articles
        try:
            rss_q = f"{clean_style} editing style animation"
            r_gn = httpx.get(
                f"https://news.google.com/rss/search?q={quote_plus(rss_q[:100])}&hl=en-US&gl=US&ceid=US:en",
                headers={"User-Agent": "YouTubeAutomationStudio/0.4"},
                follow_redirects=True,
                timeout=8.0,
            )
            if r_gn.status_code == 200 and r_gn.content:
                root = ET.fromstring(r_gn.content)
                gn_count = 0
                for item in root.findall(".//item"):
                    if gn_count >= limit_per_source:
                        break
                    title = _clean_text(item.findtext("title") or "")
                    link = (item.findtext("link") or "").strip()
                    desc = _clean_text(item.findtext("description") or "")
                    if title and link:
                        _add_source(
                            {
                                "title": title[:160],
                                "url": link,
                                "source": "Google News",
                                "snippet": desc[:380] or title,
                            }
                        )
                        gn_count += 1
        except Exception as exc:
            logger.debug("Google News style search skipped for '%s': %s", clean_style, exc)

        summary_lines = []
        for s in sources[:8]:
            meta = f"[{s['source']}] {s['title']}"
            if s.get("duration"):
                meta += f" ({s['duration']})"
            if s.get("snippet"):
                meta += f": {s['snippet'][:240]}"
            summary_lines.append(meta)

        return {
            "query": clean_style,
            "context_note": description[:240] if description else "",
            "sources": sources[:8],
            "summary_text": "\n".join(summary_lines)
            if summary_lines
            else f"No external articles fetched; analyze style principles for '{clean_style}' directly.",
        }
