"""Zero-cost neural voice narration via Microsoft Edge TTS ($0, no API key or credit card required)."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import tempfile

from app.config import Settings, get_settings
from app.providers.interfaces import VoiceGenResult

GOOGLE_TO_EDGE_VOICE_MAP = {
    "en-US-Neural2-J": "en-US-ChristopherNeural",
    "en-US-Neural2-D": "en-US-GuyNeural",
    "en-US-Neural2-A": "en-US-EricNeural",
    "en-US-Neural2-F": "en-US-JennyNeural",
    "en-US-Neural2-C": "en-US-AriaNeural",
    "en-GB-Neural2-B": "en-GB-RyanNeural",
    "en-GB-Neural2-A": "en-GB-SoniaNeural",
}


def resolve_edge_voice(requested_voice: str | None, default_voice: str = "en-US-ChristopherNeural") -> str:
    """Map legacy Google TTS voice names onto natural Edge Neural voices seamlessly."""
    v = (requested_voice or "").strip()
    if not v:
        return default_voice
    if v in GOOGLE_TO_EDGE_VOICE_MAP:
        return GOOGLE_TO_EDGE_VOICE_MAP[v]
    if "Neural" in v and not v.startswith("en-US-Neural2"):
        return v
    return default_voice


def _format_rate_pct(speaking_rate: float) -> str:
    delta = int(round((float(speaking_rate) - 1.0) * 100))
    return f"+{delta}%" if delta >= 0 else f"{delta}%"


def _format_pitch_hz(pitch: float) -> str:
    hz = int(round(float(pitch) * 2.0))
    return f"+{hz}Hz" if hz >= 0 else f"{hz}Hz"


class EdgeTTSProvider:
    """Free neural TTS adapter using edge-tts with automatic MP3-to-WAV transcode via FFmpeg."""

    provider_name = "edge_tts"
    is_mock = False

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model_name = self.settings.edge_tts_voice
        try:
            import edge_tts
        except ImportError as exc:
            raise RuntimeError("edge-tts package is required for EdgeTTSProvider (pip install edge-tts).") from exc
        self._edge_tts = edge_tts

    async def _synthesize_mp3(self, text: str, voice: str, rate: str, pitch: str, out_mp3: Path) -> None:
        comm = self._edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
        await comm.save(str(out_mp3))

    def _run_coro(self, coro) -> None:
        try:
            asyncio.get_running_loop()
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(lambda: asyncio.run(coro)).result()
        except RuntimeError:
            asyncio.run(coro)

    def synthesize(
        self,
        text: str,
        voice_name: str = "en-US-ChristopherNeural",
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ) -> VoiceGenResult:
        resolved = resolve_edge_voice(voice_name, self.settings.edge_tts_voice)
        self.model_name = resolved
        rate_str = _format_rate_pct(speaking_rate)
        pitch_str = _format_pitch_hz(pitch)

        with tempfile.TemporaryDirectory(prefix="ytbat_edgetts_") as tmp:
            tmp_dir = Path(tmp)
            mp3_path = tmp_dir / "voice.mp3"
            wav_path = tmp_dir / "voice.wav"

            self._run_coro(self._synthesize_mp3(text, resolved, rate_str, pitch_str, mp3_path))
            if not mp3_path.exists() or mp3_path.stat().st_size == 0:
                raise RuntimeError("Edge TTS returned empty audio.")

            if shutil.which(self.settings.ffmpeg_bin):
                subprocess.run(
                    [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-i",
                        str(mp3_path),
                        "-af",
                        "silenceremove=stop_periods=-1:stop_duration=0.45:stop_threshold=-42dB:detection=peak,asetpts=PTS-STARTPTS",
                        "-ar",
                        "48000",
                        "-ac",
                        "1",
                        "-c:a",
                        "pcm_s16le",
                        str(wav_path),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                audio_bytes = wav_path.read_bytes()
                mime = "audio/wav"
            else:
                audio_bytes = mp3_path.read_bytes()
                mime = "audio/mpeg"

        est_duration = max(1.0, len(text.split()) / (2.6 * max(0.5, speaking_rate)))
        return VoiceGenResult(
            audio_bytes=audio_bytes,
            mime_type=mime,
            character_count=len(text),
            duration_sec=est_duration,
            provider=self.provider_name,
            model=resolved,
            is_mock=False,
        )
