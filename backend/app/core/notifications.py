"""Optional $0 SSRF-safe webhook notifications for render-ready, failure, and OAuth-expiry alerts."""

from __future__ import annotations

import ipaddress
import logging
import socket
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import Settings, get_settings

logger = logging.getLogger("ytbat.notifications")
_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "metadata.google.internal"}


def validate_webhook_url(url: str) -> str:
    """Allow strictly public HTTPS webhook endpoints."""
    raw = (url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Webhook URL must use HTTPS.")
    host = parsed.hostname.strip().lower().rstrip(".")
    if host in _BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError(f"Blocked non-public webhook host: {host}")
    try:
        ip_obj = ipaddress.ip_address(host)
        if not ip_obj.is_global:
            raise ValueError(f"Blocked non-public webhook IP: {host}")
        return raw
    except ValueError as ip_err:
        if "Blocked non-public" in str(ip_err):
            raise
    infos = socket.getaddrinfo(host, parsed.port or 443, proto=socket.IPPROTO_TCP)
    for info in infos:
        ip_obj = ipaddress.ip_address(info[4][0])
        if not ip_obj.is_global:
            raise ValueError(f"Webhook host '{host}' resolves to a non-public IP.")
    return raw


def send_alert_webhook(
    event: str,
    title: str,
    message: str,
    details: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> bool:
    """Send a best-effort JSON webhook (Discord, Slack, or generic endpoint). Never raises."""
    cfg = settings or get_settings()
    raw_url = (getattr(cfg, "alert_webhook_url", "") or "").strip()
    if not raw_url:
        return False

    try:
        safe_url = validate_webhook_url(raw_url)
        summary = f"**[{event.upper()}] {title}**\n{message}"
        payload = {
            "event": event,
            "title": title,
            "message": message,
            "content": summary,  # Discord compatible
            "text": summary,  # Slack compatible
            "details": details or {},
        }
        resp = httpx.post(safe_url, json=payload, timeout=5.0, follow_redirects=False)
        if resp.status_code >= 400:
            logger.warning("Alert webhook returned HTTP %d for event=%s", resp.status_code, event)
            return False
        return True
    except Exception as exc:
        logger.warning("Alert webhook skipped for event=%s (%s)", event, type(exc).__name__)
        return False
