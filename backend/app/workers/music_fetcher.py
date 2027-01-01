"""Automated royalty-free music fetcher using the official Openverse Audio API (CC0 / CC-BY commercial)."""

from datetime import datetime, timezone
import hashlib
import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import RightsVerificationError
from app.db.models import AssetRights, ChannelProfile, ContentIdea, MediaAsset, Production, ScriptVersion
from app.providers.mocks import build_silent_wav
from app.providers.storage_r2 import get_storage_provider

OPENVERSE_AUDIO_API = "https://api.openverse.org/v1/audio/"
WIKIMEDIA_COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIKIMEDIA_USER_AGENT = "YouTubeAutomationStudio/0.2 (https://github.com/Constantine1-web/YTBAT; python-httpx)"
ALLOWED_COMMERCIAL_LICENSES = {"cc0", "by"}
DISALLOWED_LICENSE_MARKERS = ("nc", "nd", "noncommercial", "noderivs", "sampling")
NONCOMMERCIAL_LICENSE_RE = re.compile(
    r"(?:^|[^a-z])(?:nc|nd|noncommercial|non-commercial|noderivs)(?:$|[^a-z])|fair use|copyrighted"
)


def _strip_html(raw: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw or "")).strip()

# Curated Openverse-friendly 2-word mood queries mapped from channel tone, niche & script context
MOOD_KEYWORD_MAP: list[tuple[tuple[str, ...], str]] = [
    (("conspiracy", "classified", "declassified", "secret", "mystery", "suspense", "thriller", "covert", "shadow"), "dark suspense"),
    (("horror", "eerie", "paranormal", "ghost", "haunted", "creepy", "unexplained"), "eerie drone"),
    (("space", "quantum", "cyber", "ai", "robot", "future", "science", "satellite", "algorithm"), "electronic ambient"),
    (("history", "ancient", "empire", "war", "documentary", "archive", "historical", "century"), "cinematic documentary"),
    (("finance", "economy", "business", "startup", "market", "wealth", "invest"), "corporate minimal"),
    (("ocean", "nature", "earth", "wildlife", "forest", "calm", "meditation"), "calm ambient"),
    (("sport", "fitness", "fast", "comedy", "fun", "upbeat", "energy", "challenge"), "upbeat electronic"),
]


MAX_AUDIO_DOWNLOAD_BYTES = 35 * 1024 * 1024
ALLOWED_AUDIO_MIME_PREFIXES = ("audio/", "application/ogg")
BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata.google.internal"}


def validate_safe_public_audio_url(url: str) -> str:
    """Validate that an external audio URL uses HTTPS and resolves strictly to public IP addresses."""
    raw = (url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise RightsVerificationError("Only public HTTPS audio URLs are permitted.")
    host = parsed.hostname.strip().lower().rstrip(".")
    if host in BLOCKED_HOSTNAMES or host.endswith(".local") or host.endswith(".internal"):
        raise RightsVerificationError(f"Blocked non-public audio host: {host}")

    # Direct IP literal check first
    try:
        ip_obj = ipaddress.ip_address(host)
        if not ip_obj.is_global:
            raise RightsVerificationError(f"Blocked non-public IP address: {host}")
        return raw
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(host, parsed.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise RightsVerificationError(f"Could not resolve audio host '{host}'.") from exc

    if not infos:
        raise RightsVerificationError(f"Audio host '{host}' resolved to no addresses.")

    for info in infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if not ip_obj.is_global:
            raise RightsVerificationError(f"Audio host '{host}' resolves to a non-public IP address.")
    return raw


def _safe_download_audio_bytes(url: str, max_redirects: int = 4) -> tuple[bytes, str]:
    """Download external audio safely with SSRF checks on every redirect hop and streamed size limit."""
    current_url = validate_safe_public_audio_url(url)
    headers = {"User-Agent": "YouTubeAutomationStudio/0.2 (royalty-free-music-fetcher)"}
    with httpx.Client(follow_redirects=False, timeout=30.0) as client:
        for _ in range(max_redirects + 1):
            with client.stream("GET", current_url, headers=headers) as dl:
                if dl.status_code in {301, 302, 303, 307, 308}:
                    location = dl.headers.get("location")
                    if not location:
                        raise RightsVerificationError("Audio redirect response missing Location header.")
                    next_url = urljoin(current_url, location)
                    current_url = validate_safe_public_audio_url(next_url)
                    continue
                dl.raise_for_status()
                mime = dl.headers.get("content-type", "audio/mpeg").split(";")[0].strip().lower()
                if not any(mime.startswith(prefix) for prefix in ALLOWED_AUDIO_MIME_PREFIXES):
                    raise RightsVerificationError(f"Rejected non-audio content-type '{mime}' from remote host.")
                chunks: list[bytes] = []
                total = 0
                for chunk in dl.iter_bytes(chunk_size=65536):
                    total += len(chunk)
                    if total > MAX_AUDIO_DOWNLOAD_BYTES:
                        raise RuntimeError("Downloaded audio file exceeds 35MB safety limit.")
                    chunks.append(chunk)
                return b"".join(chunks), mime
    raise RightsVerificationError("Too many redirects while downloading audio.")


def _slugify(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip().lower()).strip("_")[:60] or "track"


def derive_music_mood_query(
    channel: ChannelProfile | None,
    production: Production,
    script: ScriptVersion | None = None,
    idea: ContentIdea | None = None,
) -> str:
    """Derive a concise 2-word Openverse audio search query from script metadata, channel tone, and story topic."""
    if idea is not None and isinstance(idea.brief, dict):
        hint = str(idea.brief.get("music_mood_query", "")).strip()
        if hint:
            return " ".join(hint.split()[:3])

    if channel is not None and isinstance(channel.default_voice_profile, dict):
        bp = channel.default_voice_profile.get("niche_blueprint")
        if isinstance(bp, dict):
            bp_mood = str((bp.get("audio_and_sfx") or {}).get("music_mood_query", "")).strip()
            if bp_mood:
                return " ".join(bp_mood.split()[:3])

    corpus_parts = [
        channel.niche if channel else "",
        channel.brand_voice_tone if channel else "",
        channel.editorial_direction if channel else "",
        production.title or "",
        production.working_topic or "",
        script.hook if script else "",
        script.full_narration[:400] if script else "",
    ]
    corpus = " ".join(corpus_parts).lower()

    best_query = "cinematic ambient"
    best_hits = 0
    for keywords, query in MOOD_KEYWORD_MAP:
        hits = sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}", corpus))
        if hits > best_hits:
            best_hits = hits
            best_query = query
    return best_query


def assess_music_license_safety(license_code: str, license_type: str = "", source_name: str = "") -> dict[str, Any]:
    """Validate whether a track license permits commercial YouTube use and assess Content-ID risk."""
    code = (license_code or "").strip().lower()
    is_blocked = any(marker in code for marker in DISALLOWED_LICENSE_MARKERS) or code not in ALLOWED_COMMERCIAL_LICENSES
    attribution_required = code == "by"

    if is_blocked:
        return {
            "allowed": False,
            "attribution_required": attribution_required,
            "content_id_risk": "high",
            "reason": f"License '{license_code}' is not cleared for commercial YouTube Shorts use (only CC0 and CC-BY allowed).",
        }

    # Crowdsourced CC sources can occasionally trigger false-positive Content ID claims if loops are reused elsewhere.
    content_id_risk = "medium" if source_name.lower() in {"freesound", "jamendo"} else "low"
    return {
        "allowed": True,
        "attribution_required": attribution_required,
        "content_id_risk": content_id_risk,
        "reason": (
            "Cleared for commercial YouTube use. Attribution required in video description."
            if attribution_required
            else "Public domain dedication (CC0) cleared for commercial YouTube use."
        ),
    }


class RoyaltyFreeMusicFetcher:
    """Searches and downloads verified commercial-use royalty-free tracks via Openverse API."""

    def __init__(self, db: Session, settings: Settings | None = None, use_mock: bool = False):
        self.db = db
        self.settings = settings or get_settings()
        self.use_mock = use_mock
        self.storage = get_storage_provider(self.settings)

    def search_tracks(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Query Openverse Audio API for commercial CC0 / CC-BY music tracks."""
        if self.use_mock:
            return [
                {
                    "id": f"mock-openverse-{_slugify(query)}",
                    "title": f"Documentary Pulse ({query[:24]})",
                    "creator": "Mock Openverse Composer",
                    "license": "cc0",
                    "license_version": "1.0",
                    "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                    "url": "https://mock.local/audio/documentary_pulse.wav",
                    "foreign_landing_url": "https://openverse.org/audio/mock-1",
                    "source": "wikimedia",
                    "duration": 65000,
                    "attribution": '"Documentary Pulse" (CC0 1.0 Public Domain)',
                    "safety": assess_music_license_safety("cc0", "commercial", "wikimedia"),
                }
            ]

        params = {
            "q": query,
            "license": "cc0,by",
            "license_type": "commercial",
            "page_size": max(5, min(20, limit * 2)),
        }
        resp = httpx.get(
            OPENVERSE_AUDIO_API,
            params=params,
            headers={"User-Agent": "YouTubeAutomationStudio/0.1 (royalty-free-music-fetcher)"},
            timeout=15.0,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if not results and len(query.split()) > 2:
            params["q"] = " ".join(query.split()[:2])
            resp = httpx.get(
                OPENVERSE_AUDIO_API,
                params=params,
                headers={"User-Agent": "YouTubeAutomationStudio/0.1 (royalty-free-music-fetcher)"},
                timeout=15.0,
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])

        safe_tracks: list[dict[str, Any]] = []
        for item in results:
            lic = str(item.get("license", "")).lower()
            source = str(item.get("source", ""))
            safety = assess_music_license_safety(lic, "commercial", source)
            if not safety["allowed"]:
                continue
            audio_url = item.get("url")
            if not audio_url:
                continue
            duration_ms = int(item.get("duration") or 0)
            if duration_ms and duration_ms < 15000:
                continue  # skip tiny sound effects (<15s)
            safe_tracks.append(
                {
                    "id": str(item.get("id", "")),
                    "title": str(item.get("title") or "Untitled Track"),
                    "creator": str(item.get("creator") or "Unknown Creator"),
                    "license": lic,
                    "license_version": str(item.get("license_version") or ""),
                    "license_url": item.get("license_url") or "",
                    "url": audio_url,
                    "foreign_landing_url": item.get("foreign_landing_url") or audio_url,
                    "source": source,
                    "duration": duration_ms,
                    "attribution": item.get("attribution")
                    or f'"{item.get("title")}" by {item.get("creator")} ({lic.upper()})',
                    "safety": safety,
                }
            )
            if len(safe_tracks) >= limit:
                break
        return safe_tracks

    def download_and_register(
        self,
        owner_user_id: UUID,
        track: dict[str, Any],
        production_id: UUID | None = None,
    ) -> MediaAsset:
        """Download a cleared track, store it cleanly, and attach a full AssetRights record."""
        lic = str(track.get("license", "")).lower()
        source = str(track.get("source", "openverse"))
        safety = assess_music_license_safety(lic, "commercial", source)
        if not safety["allowed"]:
            raise RightsVerificationError(safety["reason"])

        if self.use_mock:
            raw_bytes = build_silent_wav(duration_sec=6.0, freq_hz=110.0)
            ext = "wav"
            mime = "audio/wav"
        else:
            raw_bytes, mime = _safe_download_audio_bytes(str(track["url"]))
            if len(raw_bytes) < 4096:
                raise RuntimeError("Downloaded audio file is unexpectedly small; aborting.")
            ext = "ogg" if "ogg" in mime else "wav" if "wav" in mime else "flac" if "flac" in mime else "mp3"

        sha = hashlib.sha256(raw_bytes).hexdigest()
        existing = self.db.scalar(
            select(MediaAsset).where(
                MediaAsset.owner_user_id == owner_user_id,
                MediaAsset.asset_type == "music_track",
                MediaAsset.sha256 == sha,
            )
        )
        if existing is not None:
            return existing

        license_label = (
            f"CC-{lic.upper()}-{track.get('license_version', '').strip()}"
            if lic == "by"
            else f"CC0-{track.get('license_version', '1.0').strip()}"
        )
        rights = AssetRights(
            owner_user_id=owner_user_id,
            source_type="explicitly_licensed" if lic == "by" else "public_domain",
            licensor_name=str(track.get("creator") or source),
            license_name=license_label.rstrip("-"),
            license_url=track.get("license_url") or track.get("foreign_landing_url"),
            attribution_required=safety["attribution_required"],
            attribution_text=str(track.get("attribution") or "") if safety["attribution_required"] else None,
            commercial_use_allowed=True,
            verified_by_owner=False,
            notes=(
                f"Auto-fetched from Openverse ({source}). "
                f"Content-ID risk tier: {safety['content_id_risk']}. "
                "Keep license/attribution evidence for dispute protection."
            ),
            evidence_metadata={
                "provider": "openverse",
                "source": source,
                "openverse_id": track.get("id"),
                "foreign_landing_url": track.get("foreign_landing_url"),
                "content_id_risk": safety["content_id_risk"],
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        self.db.add(rights)
        self.db.flush()

        provider_tag = (
            "wikimedia_commons"
            if source == "wikimedia" and str(track.get("id", "")).startswith("wikimedia-")
            else "openverse"
        )
        slug = _slugify(str(track.get("title") or "track"))
        storage_key = f"music_library/{provider_tag}/{sha[:10]}_{slug}.{ext}"
        self.storage.save_bytes(storage_key, raw_bytes, content_type=mime)

        duration_sec = round(int(track.get("duration") or 0) / 1000.0, 2) if track.get("duration") else None
        asset = MediaAsset(
            owner_user_id=owner_user_id,
            production_id=production_id,
            rights_id=rights.id,
            asset_type="music_track",
            storage_backend=self.storage.backend_name,
            storage_key=storage_key,
            mime_type=mime,
            file_size_bytes=len(raw_bytes),
            duration_sec=duration_sec,
            sha256=sha,
            provider=provider_tag,
            model=source,
            is_intermediate=False,
        )
        self.db.add(asset)
        self.db.commit()
        self.db.refresh(asset)
        return asset

    def search_wikimedia_tracks(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Query Wikimedia Commons Audio (filetype:audio) for cleared CC0 / Public Domain / CC-BY music tracks."""
        if self.use_mock:
            return []
        headers = {"User-Agent": WIKIMEDIA_USER_AGENT}
        resp = httpx.get(
            WIKIMEDIA_COMMONS_API,
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": f"filetype:audio {query}",
                "gsrnamespace": 6,
                "gsrlimit": max(8, limit * 2),
                "prop": "imageinfo",
                "iiprop": "url|mime|size|extmetadata",
                "format": "json",
            },
            headers=headers,
            timeout=15.0,
        )
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {}) or {}
        sorted_pages = sorted(pages.values(), key=lambda p: p.get("index", 999))
        safe_tracks: list[dict[str, Any]] = []
        for page in sorted_pages:
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = str(info.get("mime") or "").lower()
            if mime not in {"audio/mpeg", "audio/mp3", "audio/ogg", "application/ogg", "audio/wav", "audio/x-wav", "audio/flac"}:
                continue
            size = int(info.get("size") or 0)
            if size < 150_000 or size > 25_000_000:
                continue
            audio_url = str(info.get("url") or "")
            if not audio_url:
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

            lic_code = "cc0" if is_pd else "by"
            safety = assess_music_license_safety(lic_code, "commercial", "wikimedia")
            artist = _strip_html((meta.get("Artist") or {}).get("value", ""))[:80] or "Wikimedia Commons Composer"
            title_clean = str(page.get("title", "")).replace("File:", "").rsplit(".", 1)[0][:80]
            lic_url = str((meta.get("LicenseUrl") or {}).get("value", "")) or str(info.get("descriptionurl") or "")

            safe_tracks.append(
                {
                    "id": f"wikimedia-{page.get('pageid', _slugify(title_clean))}",
                    "title": title_clean or "Archival Soundtrack",
                    "creator": artist,
                    "license": lic_code,
                    "license_version": lic_short or ("1.0" if is_pd else "4.0"),
                    "license_url": lic_url or audio_url,
                    "url": audio_url,
                    "foreign_landing_url": str(info.get("descriptionurl") or audio_url),
                    "source": "wikimedia",
                    "duration": 0,
                    "attribution": None if is_pd else f'"{title_clean}" by {artist} ({lic_short}, Wikimedia Commons)',
                    "safety": safety,
                }
            )
            if len(safe_tracks) >= limit:
                break
        return safe_tracks

    def fetch_best_for_production(
        self,
        production: Production,
        mood_query: str | None = None,
        channel: ChannelProfile | None = None,
        script: ScriptVersion | None = None,
    ) -> MediaAsset | None:
        """Fetch a cleared royalty-free track tailored to channel tone & script across Openverse + Wikimedia Audio."""
        if channel is None:
            channel = self.db.get(ChannelProfile, production.channel_id)
        idea = self.db.get(ContentIdea, production.idea_id) if production.idea_id else None
        query = (mood_query or "").strip() or derive_music_mood_query(channel, production, script, idea)

        tracks: list[dict[str, Any]] = []
        ordered_queries: list[str] = []
        for q in (query, "ambient instrumental", "cinematic", "ambient", "dark suspense", "piano"):
            if q and q not in ordered_queries:
                ordered_queries.append(q)

        for q in ordered_queries:
            try:
                tracks.extend(self.search_tracks(q, limit=4))
            except Exception:
                pass
            if len(tracks) >= 4:
                break
            try:
                tracks.extend(self.search_wikimedia_tracks(q, limit=4))
            except Exception:
                pass
            if len(tracks) >= 4:
                break

        # Also keep Wikimedia archival music candidates available if Openverse CDN fails download
        if len(tracks) < 3:
            try:
                tracks.extend(self.search_wikimedia_tracks(query, limit=4))
            except Exception:
                pass

        # Prefer CC0 (lowest attribution & Content-ID overhead), then Wikimedia CC-BY, then other CC-BY
        tracks.sort(
            key=lambda t: (
                0 if t.get("license") == "cc0" else 1,
                0 if t["safety"]["content_id_risk"] == "low" else 1,
            )
        )
        for candidate in tracks:
            try:
                asset = self.download_and_register(
                    owner_user_id=production.owner_user_id,
                    track=candidate,
                    production_id=None,  # reusable across the channel music library
                )
                production.music_asset_id = asset.id
                self.db.commit()
                return asset
            except Exception:
                continue
        return None
