"""Zero-cost neural voice narration via Microsoft Edge TTS ($0, no API key or credit card required)."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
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
    # Kokoro & Aura reverse-mapping so switching providers never breaks channel voice profiles
    "am_michael": "en-US-AndrewMultilingualNeural",
    "am_adam": "en-US-GuyNeural",
    "am_fenrir": "en-US-ChristopherNeural",
    "bm_george": "en-GB-RyanNeural",
    "bm_daniel": "en-GB-RyanNeural",
    "af_heart": "en-US-EmmaMultilingualNeural",
    "af_bella": "en-US-AriaNeural",
    "af_nova": "en-US-AvaMultilingualNeural",
    "bf_emma": "en-GB-SoniaNeural",
    "apollo": "en-US-AndrewMultilingualNeural",
    "orion": "en-US-ChristopherNeural",
    "arcas": "en-US-GuyNeural",
    "odysseus": "en-GB-RyanNeural",
    "thalia": "en-US-AvaMultilingualNeural",
    "athena": "en-US-EmmaMultilingualNeural",
    "luna": "en-US-AriaNeural",
}


SAME_FAMILY_FALLBACK: dict[str, list[str]] = {
    "en-US-AndrewMultilingualNeural": ["en-US-BrianMultilingualNeural"],
    "en-US-BrianMultilingualNeural": ["en-US-AndrewMultilingualNeural"],
    "en-US-ChristopherNeural": ["en-US-GuyNeural"],
    "en-US-GuyNeural": ["en-US-ChristopherNeural"],
    "en-GB-RyanNeural": ["en-GB-ThomasNeural"],
    "en-US-AvaMultilingualNeural": ["en-US-EmmaMultilingualNeural"],
    "en-US-EmmaMultilingualNeural": ["en-US-AvaMultilingualNeural"],
    "en-US-AriaNeural": ["en-US-JennyNeural"],
    "en-GB-SoniaNeural": ["en-GB-LibbyNeural"],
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


def prepare_tts_narration_text(text: str) -> str:
    """Normalize punctuation and paragraph pauses so neural voices read with expressive breathing & stops."""
    paragraphs: list[str] = []
    for raw_para in re.split(r"\n\s*\n+", str(text or "").strip()):
        p = raw_para.replace("\n", " ")
        # Convert double-hyphens to true em-dashes and ensure breathing spacing
        p = re.sub(r"\s*--\s*", " — ", p)
        # Fix missing space after sentence/clause punctuation (avoid breaking decimals like 3.5 or U.S.)
        p = re.sub(r"([,;?!:])([A-Za-z])", r"\1 \2", p)
        p = re.sub(r"([a-z0-9]{2,})\.([A-Z])", r"\1. \2", p)
        p = re.sub(r"[ \t]+", " ", p).strip()
        if not p:
            continue
        if p[-1] not in ".?!:…—\"'”":
            p += "."
        paragraphs.append(p)
    return "\n\n".join(paragraphs)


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
        spoken_text = prepare_tts_narration_text(text)
        rate_str = _format_rate_pct(speaking_rate)
        pitch_str = _format_pitch_hz(pitch)

        with tempfile.TemporaryDirectory(prefix="ytbat_edgetts_") as tmp:
            tmp_dir = Path(tmp)
            mp3_path = tmp_dir / "voice.mp3"
            wav_path = tmp_dir / "voice.wav"

            # Retry the EXACT locked voice first (up to 3 times) so voice identity never silently swaps accents
            candidate_voices: list[str] = [resolved, resolved, resolved]
            for alt in SAME_FAMILY_FALLBACK.get(resolved, []):
                if alt and alt not in candidate_voices:
                    candidate_voices.append(alt)

            last_exc: Exception | None = None
            for idx, voice_try in enumerate(candidate_voices):
                try:
                    self._run_coro(self._synthesize_mp3(spoken_text, voice_try, rate_str, pitch_str, mp3_path))
                    if mp3_path.exists() and mp3_path.stat().st_size > 0:
                        resolved = voice_try
                        self.model_name = voice_try
                        last_exc = None
                        break
                    last_exc = RuntimeError(f"Edge TTS returned empty audio for voice '{voice_try}'.")
                except Exception as exc:
                    last_exc = exc
                    if mp3_path.exists():
                        mp3_path.unlink(missing_ok=True)
                    import time
                    time.sleep(1.0 * (idx + 1))

            if last_exc is not None or not mp3_path.exists() or mp3_path.stat().st_size == 0:
                raise last_exc or RuntimeError("Edge TTS returned empty audio across locked voice retries.")

            if shutil.which(self.settings.ffmpeg_bin):
                subprocess.run(
                    [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-i",
                        str(mp3_path),
                        "-af",
                        "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-54dB:stop_periods=-1:stop_duration=0.45:stop_threshold=-54dB:stop_silence=0.35,asetpts=PTS-STARTPTS",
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
