"""Optional ElevenLabs Free-Tier Expressive Voice Adapter (10,000 chars/month free, no card)."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile

import httpx

from app.config import Settings, get_settings
from app.providers.interfaces import VoiceGenResult

ELEVENLABS_DEFAULT_VOICES: list[dict[str, str]] = [
    {"id": "pNInz6obpgDQGcFmaJgB", "label": "Adam · Documentary Storyteller (Male)"},
    {"id": "ErXwobaYiN019PkySvjV", "label": "Antoni · Crisp Narrative (Male)"},
    {"id": "EXAVITQu4vr4xnSDxMaL", "label": "Sarah / Bella · Warm Expressive (Female)"},
    {"id": "21m00Tcm4TlvDq8ikWAM", "label": "Rachel · Clear Journalism (Female)"},
    {"id": "TxGEqnHWrfWFTfGW9XjX", "label": "Josh · Energetic Shorts Host (Male)"},
]


def resolve_elevenlabs_voice_id(requested_voice: str | None) -> str:
    raw = (requested_voice or "").strip()
    if len(raw) >= 18 and raw.isalnum():
        return raw
    low = raw.lower()
    if any(k in low for k in ("bella", "aria", "jenny", "luna", "heart")):
        return "EXAVITQu4vr4xnSDxMaL"
    if any(k in low for k in ("ava", "nova", "thalia", "emma", "athena")):
        return "21m00Tcm4TlvDq8ikWAM"
    if any(k in low for k in ("guy", "arcas")):
        return "TxGEqnHWrfWFTfGW9XjX"
    if any(k in low for k in ("ryan", "george", "daniel")):
        return "ErXwobaYiN019PkySvjV"
    return "pNInz6obpgDQGcFmaJgB"


class ElevenLabsFreeTTSProvider:
    """Uses ElevenLabs v1 TTS API with expressive stability/style tuning (optional owner-provided free key)."""

    provider_name = "elevenlabs_free"
    is_mock = False

    def __init__(self, settings: Settings | None = None, api_key_override: str = ""):
        self.settings = settings or get_settings()
        self.api_key = (api_key_override or self.settings.elevenlabs_api_key or "").strip()
        self.model_name = self.settings.elevenlabs_model

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def synthesize(
        self,
        text: str,
        voice_name: str = "pNInz6obpgDQGcFmaJgB",
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ) -> VoiceGenResult:
        if not self.is_configured:
            raise RuntimeError("ElevenLabs API key is not configured.")

        from app.providers.voice_edge import prepare_tts_narration_text

        voice_id = resolve_elevenlabs_voice_id(voice_name)
        spoken = prepare_tts_narration_text(text)
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        headers = {
            "xi-api-key": self.api_key,
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
        }
        payload = {
            "text": spoken,
            "model_id": self.model_name,
            "voice_settings": {
                "stability": 0.42,
                "similarity_boost": 0.78,
                "style": 0.45,
                "use_speaker_boost": True,
            },
        }
        resp = httpx.post(url, headers=headers, json=payload, timeout=60.0)
        if resp.status_code != 200:
            raise RuntimeError(f"ElevenLabs HTTP {resp.status_code}: {resp.text[:240]}")

        with tempfile.TemporaryDirectory(prefix="ytbat_el_") as tmp:
            tmp_dir = Path(tmp)
            mp3_path = tmp_dir / "el.mp3"
            wav_path = tmp_dir / "el_48k.wav"
            mp3_path.write_bytes(resp.content)
            if shutil.which(self.settings.ffmpeg_bin):
                speed = max(0.85, min(1.20, float(speaking_rate or 1.0)))
                af = ["aresample=48000"]
                if abs(speed - 1.0) >= 0.02:
                    af.append(f"atempo={speed:.3f}")
                af.append("loudnorm=I=-16:TP=-1.5:LRA=9")
                subprocess.run(
                    [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-i",
                        str(mp3_path),
                        "-af",
                        ",".join(af),
                        "-ac",
                        "1",
                        "-ar",
                        "48000",
                        "-c:a",
                        "pcm_s16le",
                        str(wav_path),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                wav_bytes = wav_path.read_bytes()
            else:
                wav_bytes = resp.content

        est_duration = max(1.0, len(spoken.split()) / (2.5 * max(0.6, speaking_rate)))
        return VoiceGenResult(
            audio_bytes=wav_bytes,
            mime_type="audio/wav",
            character_count=len(spoken),
            duration_sec=est_duration,
            provider=self.provider_name,
            model=f"{self.model_name}:{voice_id[:8]}",
            is_mock=False,
        )
