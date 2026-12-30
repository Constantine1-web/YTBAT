"""$0.00 Expressive Cloud Voice via Cloudflare Workers AI Deepgram Aura-2 (10,000 free neurons/day, no card)."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile

import httpx

from app.config import Settings, get_settings
from app.providers.interfaces import VoiceGenResult

AURA_SPEAKER_CATALOG: list[dict[str, str]] = [
    {"id": "apollo", "label": "Apollo · Engaging Storyteller (US Male)", "style": "Confident & conversational"},
    {"id": "orion", "label": "Orion · Deep Investigative (US Male)", "style": "Documentary & thriller"},
    {"id": "arcas", "label": "Arcas · Energetic Explainer (US Male)", "style": "Fast & informative"},
    {"id": "odysseus", "label": "Odysseus · Authoritative Documentary", "style": "Deep narrative"},
    {"id": "thalia", "label": "Thalia · Warm Expressive Host (US Female)", "style": "Clear & emotive"},
    {"id": "athena", "label": "Athena · Storytelling & Journalism", "style": "Lucid & crisp"},
    {"id": "luna", "label": "Luna · Bright Natural Host", "style": "Lifestyle & tech"},
    {"id": "zeus", "label": "Zeus · Commanding Voiceover", "style": "Dramatic hooks"},
]

VOICE_ALIAS_TO_AURA: dict[str, str] = {
    "am_michael": "apollo",
    "am_adam": "arcas",
    "am_fenrir": "orion",
    "bm_george": "odysseus",
    "bm_daniel": "orion",
    "af_heart": "athena",
    "af_bella": "luna",
    "af_nova": "thalia",
    "bf_emma": "thalia",
    "en-US-AndrewMultilingualNeural": "apollo",
    "en-US-ChristopherNeural": "orion",
    "en-US-GuyNeural": "arcas",
    "en-GB-RyanNeural": "odysseus",
    "en-US-AvaMultilingualNeural": "thalia",
    "en-US-AriaNeural": "luna",
}


def resolve_aura_speaker(requested_voice: str | None) -> str:
    raw = (requested_voice or "").strip()
    valid = {s["id"] for s in AURA_SPEAKER_CATALOG}
    if raw in valid:
        return raw
    return VOICE_ALIAS_TO_AURA.get(raw, "apollo")


class CloudflareAuraTTSProvider:
    """Calls Cloudflare Workers AI @cf/deepgram/aura-2-en for natural conversational & documentary narration."""

    provider_name = "cloudflare_aura"
    is_mock = False

    def __init__(
        self,
        settings: Settings | None = None,
        account_id_override: str = "",
        api_token_override: str = "",
    ):
        self.settings = settings or get_settings()
        self.account_id = (account_id_override or self.settings.cloudflare_account_id or "").strip()
        self.api_token = (api_token_override or self.settings.cloudflare_ai_api_token or "").strip()
        self.model_id = "@cf/deepgram/aura-2-en"
        self.model_name = "aura-2-en"

    @property
    def is_configured(self) -> bool:
        return bool(self.account_id and self.api_token)

    def _post_aura(self, chunk_text: str, speaker: str) -> bytes:
        url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{self.model_id}"
        headers = {"Authorization": f"Bearer {self.api_token}", "Content-Type": "application/json"}
        resp = httpx.post(
            url,
            headers=headers,
            json={"text": chunk_text, "speaker": speaker, "encoding": "mp3"},
            timeout=45.0,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Cloudflare Aura-2 HTTP {resp.status_code}: {resp.text[:220]}")
        if not resp.content or len(resp.content) < 512:
            raise RuntimeError("Cloudflare Aura-2 returned empty audio.")
        return resp.content

    def synthesize(
        self,
        text: str,
        voice_name: str = "apollo",
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ) -> VoiceGenResult:
        if not self.is_configured:
            raise RuntimeError("Cloudflare Account ID and Workers AI token are required for Aura-2 TTS.")

        from app.providers.voice_edge import prepare_tts_narration_text

        speaker = resolve_aura_speaker(voice_name)
        self.model_name = f"aura-2:{speaker}"
        spoken = prepare_tts_narration_text(text)

        # Split long inputs along sentence boundaries under 1400 chars per request
        chunks: list[str] = []
        buf = ""
        for para in spoken.split("\n\n"):
            if len(buf) + len(para) + 2 <= 1350:
                buf = f"{buf}\n\n{para}".strip()
            else:
                if buf:
                    chunks.append(buf)
                buf = para[:1350]
        if buf:
            chunks.append(buf)

        with tempfile.TemporaryDirectory(prefix="ytbat_aura_") as tmp:
            tmp_dir = Path(tmp)
            part_files: list[Path] = []
            for idx, ch in enumerate(chunks or [spoken[:1350]]):
                mp3_bytes = self._post_aura(ch, speaker)
                p = tmp_dir / f"part_{idx}.mp3"
                p.write_bytes(mp3_bytes)
                part_files.append(p)

            if len(part_files) == 1:
                merged_in = part_files[0]
            else:
                concat_txt = tmp_dir / "concat.txt"
                concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in part_files), encoding="utf-8")
                merged_in = tmp_dir / "merged.mp3"
                subprocess.run(
                    [self.settings.ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(merged_in)],
                    check=True,
                    capture_output=True,
                    text=True,
                )

            out_wav = tmp_dir / "aura_48k.wav"
            atempo = max(0.85, min(1.20, float(speaking_rate or 1.0)))
            af = [f"aresample=48000"]
            if abs(atempo - 1.0) >= 0.02:
                af.append(f"atempo={atempo:.3f}")
            af.append("loudnorm=I=-16:TP=-1.5:LRA=9")
            if shutil.which(self.settings.ffmpeg_bin):
                subprocess.run(
                    [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-i",
                        str(merged_in),
                        "-af",
                        ",".join(af),
                        "-ac",
                        "1",
                        "-ar",
                        "48000",
                        "-c:a",
                        "pcm_s16le",
                        str(out_wav),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                wav_bytes = out_wav.read_bytes()
            else:
                wav_bytes = merged_in.read_bytes()

        est_duration = max(1.0, len(spoken.split()) / (2.5 * max(0.6, speaking_rate)))
        return VoiceGenResult(
            audio_bytes=wav_bytes,
            mime_type="audio/wav",
            character_count=len(spoken),
            duration_sec=est_duration,
            provider=self.provider_name,
            model=speaker,
            is_mock=False,
        )
