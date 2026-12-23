"""Pre-upload YouTube Policy, Monetization, and Music Copyright/Content-ID Risk Scanner."""

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AssetRights, MediaAsset, Production, ScriptVersion

# Deterministic pre-upload policy & advertiser-friendliness keyword risk rules
POLICY_RULES: list[tuple[str, str, str, list[str]]] = [
    (
        "self_harm_or_dangerous_act",
        "high",
        "Potential self-harm or dangerous instruction language detected (YouTube Community Guidelines strike risk).",
        [r"\bhow to (hurt|harm|kill|make a bomb|build a weapon|bypass security)\b", r"\bsuicide method\b"],
    ),
    (
        "medical_misinformation",
        "high",
        "Potential unverified medical claim language detected.",
        [r"\bguaranteed cure\b", r"\bcures cancer\b", r"\bdoctors don't want you to know\b", r"\b100% proven cure\b"],
    ),
    (
        "deceptive_or_hate_risk",
        "medium",
        "Sensationalist / absolute-truth wording may trigger YouTube misinformation or advertiser-friendly flags.",
        [r"\b100% proven conspiracy\b", r"\bthey are definitely hiding\b", r"\bthe government secretly poisoned everyone\b"],
    ),
    (
        "clickbait_or_spam",
        "low",
        "Clickbait framing detected; tighten around specific documented facts.",
        [r"\byou won't believe\b", r"\bshocking truth they banned\b", r"\bshare before it's deleted\b"],
    ),
]


def scan_production_policy_risk(db: Session, production: Production) -> dict[str, Any]:
    """Scan title, description, script, and music rights for YouTube policy & Content-ID risks.

    NOTE: Pre-upload scanning reduces obvious risk, but only YouTube's internal automated
    review and Content ID check after upload can authoritatively confirm copyright claims.
    """
    script = db.scalar(
        select(ScriptVersion).where(
            ScriptVersion.production_id == production.id,
            ScriptVersion.is_active.is_(True),
        )
    )
    corpus = "\n".join(
        [
            production.proposed_youtube_title or production.title or "",
            production.proposed_youtube_description or "",
            script.full_narration if script else "",
        ]
    ).lower()

    content_flags: list[dict[str, str]] = []
    highest_risk = "low"
    risk_rank = {"low": 0, "medium": 1, "high": 2}

    for rule_id, severity, message, patterns in POLICY_RULES:
        for pat in patterns:
            if re.search(pat, corpus, flags=re.IGNORECASE):
                content_flags.append({"rule": rule_id, "severity": severity, "message": message})
                if risk_rank[severity] > risk_rank[highest_risk]:
                    highest_risk = severity
                break

    # Scan all linked music & media assets for licensing and Content-ID risks
    # Include reusable channel library music track linked via production.music_asset_id (production_id may be None)
    assets = list(db.scalars(select(MediaAsset).where(MediaAsset.production_id == production.id)))
    if production.music_asset_id:
        linked_music = db.get(MediaAsset, production.music_asset_id)
        if linked_music is not None and all(a.id != linked_music.id for a in assets):
            assets.append(linked_music)
    music_flags: list[dict[str, Any]] = []
    music_risk = "low"
    missing_attributions: list[str] = []

    desc_lower = (production.proposed_youtube_description or "").lower()
    for asset in assets:
        rights = db.get(AssetRights, asset.rights_id)
        if rights is None or not rights.commercial_use_allowed:
            music_risk = "high"
            music_flags.append(
                {
                    "asset_id": str(asset.id),
                    "asset_type": asset.asset_type,
                    "severity": "high",
                    "message": "Asset lacks commercial-use license rights record (high copyright strike risk).",
                }
            )
            continue

        if asset.asset_type == "music_track":
            ev = rights.evidence_metadata or {}
            cid_risk = str(ev.get("content_id_risk", "low"))
            if risk_rank.get(cid_risk, 0) > risk_rank[music_risk]:
                music_risk = cid_risk
            if cid_risk in {"medium", "high"}:
                music_flags.append(
                    {
                        "asset_id": str(asset.id),
                        "asset_type": asset.asset_type,
                        "severity": cid_risk,
                        "message": f"Music track ({rights.license_name}) carries {cid_risk} Content-ID false-positive risk; verify on YouTube Studio Checks after private upload.",
                    }
                )
            if rights.attribution_required and rights.attribution_text:
                if rights.attribution_text.lower()[:24] not in desc_lower:
                    missing_attributions.append(rights.attribution_text)

    if missing_attributions:
        music_flags.append(
            {
                "asset_id": None,
                "asset_type": "music_track",
                "severity": "medium",
                "message": f"CC-BY attribution missing from YouTube description ({len(missing_attributions)} track(s)).",
            }
        )
        if risk_rank["medium"] > risk_rank[music_risk]:
            music_risk = "medium"

    overall_risk = highest_risk if risk_rank[highest_risk] >= risk_rank[music_risk] else music_risk
    verdict = (
        "blocked_policy_risk"
        if overall_risk == "high"
        else "review_warnings"
        if overall_risk == "medium"
        else "clear_pre_upload"
    )

    return {
        "overall_risk": overall_risk,
        "verdict": verdict,
        "content_risk": highest_risk,
        "music_risk": music_risk,
        "content_flags": content_flags,
        "music_flags": music_flags,
        "missing_attributions": missing_attributions,
        "synthetic_media_disclosed": production.contains_synthetic_media,
        "disclaimer": (
            "Pre-upload screening catches known policy, license, and attribution risks, "
            "but cannot guarantee YouTube's internal Content ID or moderation verdict before upload."
        ),
    }
