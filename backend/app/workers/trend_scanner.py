"""Zero-cost live trend & news source connector via public Google News RSS and arXiv feeds."""

from datetime import datetime, timezone
from html import unescape
import logging
import re
from typing import Any
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import httpx

logger = logging.getLogger("ytbat.trend_scanner")

DEFAULT_HEADERS = {
    "User-Agent": "YouTubeAutomationStudio/0.3 (https://github.com/Constantine1-web/YTBAT)",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}


def _clean_html_text(raw: str) -> str:
    txt = unescape(re.sub(r"<[^>]+>", " ", raw or ""))
    return re.sub(r"\s+", " ", txt).strip()


def fetch_trending_news_sources(
    query: str,
    limit: int = 4,
    include_arxiv: bool = False,
    use_mock: bool = False,
) -> list[dict[str, Any]]:
    """Fetch timely dated news/research links matching a topic or niche without paid APIs."""
    clean_q = re.sub(r"\s+", " ", (query or "").strip())
    if not clean_q:
        return []

    if use_mock:
        now_iso = datetime.now(timezone.utc).isoformat()
        return [
            {
                "title": f"Latest Field Analysis on {clean_q[:60]}",
                "url": "https://news.google.com/articles/mock-trend-1",
                "publisher": "Mock Science Wire",
                "published_at": now_iso,
                "source_tier": "secondary",
                "summary": f"Current developments and verified reporting covering {clean_q}.",
                "credibility_score": 84.0,
            }
        ][:limit]

    results: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    # 1) Google News RSS (free, no key, works dynamically for every niche & breaking topic)
    try:
        rss_url = f"https://news.google.com/rss/search?q={quote_plus(clean_q[:100])}&hl=en-US&gl=US&ceid=US:en"
        resp = httpx.get(rss_url, headers=DEFAULT_HEADERS, follow_redirects=True, timeout=10.0)
        if resp.status_code == 200 and resp.content:
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item"):
                if len(results) >= limit:
                    break
                title = _clean_html_text(item.findtext("title") or "")
                link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()
                source_el = item.find("source")
                publisher = _clean_html_text(source_el.text if source_el is not None and source_el.text else "") or "Google News"
                desc = _clean_html_text(item.findtext("description") or "")[:360]
                if not title or not link or link in seen_urls:
                    continue
                seen_urls.add(link)
                results.append(
                    {
                        "title": title[:180],
                        "url": link,
                        "publisher": publisher[:100],
                        "published_at": pub_date or datetime.now(timezone.utc).isoformat(),
                        "source_tier": "secondary",
                        "summary": f"{title}. {desc}".strip()[:460],
                        "credibility_score": 82.0,
                    }
                )
    except Exception as exc:
        logger.debug("Google News RSS lookup skipped for '%s': %s", clean_q, exc)

    # 2) Optional arXiv preprints when science/space/AI/physics keywords appear
    science_hint = include_arxiv or any(
        k in clean_q.lower()
        for k in ("science", "physics", "space", "quantum", "ai", "biology", "medicine", "tech", "engineer", "climate")
    )
    if science_hint and len(results) < limit:
        try:
            ax_url = f"https://export.arxiv.org/api/query?search_query=all:{quote_plus(clean_q[:80])}&start=0&max_results={max(2, limit)}"
            resp = httpx.get(ax_url, headers=DEFAULT_HEADERS, follow_redirects=True, timeout=10.0)
            if resp.status_code == 200 and resp.content:
                root = ET.fromstring(resp.content)
                ns = {"atom": "http://www.w3.org/2005/Atom"}
                for entry in root.findall("atom:entry", ns):
                    if len(results) >= limit:
                        break
                    title = _clean_html_text(entry.findtext("atom:title", "", ns))
                    link = (entry.findtext("atom:id", "", ns) or "").strip()
                    summary = _clean_html_text(entry.findtext("atom:summary", "", ns))[:420]
                    published = (entry.findtext("atom:published", "", ns) or "").strip()
                    if not title or not link or link in seen_urls:
                        continue
                    seen_urls.add(link)
                    results.append(
                        {
                            "title": title[:180],
                            "url": link,
                            "publisher": "arXiv Preprint Archive",
                            "published_at": published or datetime.now(timezone.utc).isoformat(),
                            "source_tier": "primary",
                            "summary": summary or title,
                            "credibility_score": 90.0,
                        }
                    )
        except Exception as exc:
            logger.debug("arXiv RSS lookup skipped for '%s': %s", clean_q, exc)

    return results[:limit]
