"""Unlimited $0 Expressive Open-Weight Neural TTS via Kokoro-82M (kokoro-onnx, Apache 2.0)."""

from __future__ import annotations

import io
import logging
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

import httpx

from app.config import Settings, get_settings
from app.providers.interfaces import VoiceGenResult

logger = logging.getLogger("ytbat.voice_kokoro")

KOKORO_MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx"
)
KOKORO_VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
)

KOKORO_VOICE_CATALOG: list[dict[str, str]] = [
    {"id": "am_michael", "label": "Michael · Warm Storyteller (US Male)", "lang": "en-us", "style": "Vox / documentary"},
    {"id": "am_adam", "label": "Adam · Crisp Authority (US Male)", "lang": "en-us", "style": "Finance / explainer"},
    {"id": "am_fenrir", "label": "Fenrir · Deep Dramatic (US Male)", "lang": "en-us", "style": "Mystery / suspense"},
    {"id": "bm_george", "label": "George · British Documentary (UK Male)", "lang": "en-gb", "style": "History / essay"},
    {"id": "bm_daniel", "label": "Daniel · Calm Investigative (UK Male)", "lang": "en-gb", "style": "Forensic / analysis"},
    {"id": "af_heart", "label": "Heart · Expressive Lead (US Female)", "lang": "en-us", "style": "Warm storytelling"},
    {"id": "af_bella", "label": "Bella · Conversational Bright (US Female)", "lang": "en-us", "style": "Curious / lifestyle"},
    {"id": "af_nova", "label": "Nova · Crisp Modern Host (US Female)", "lang": "en-us", "style": "Science / tech"},
    {"id": "bf_emma", "label": "Emma · Refined British Host (UK Female)", "lang": "en-gb", "style": "Editorial / culture"},
]

VOICE_ALIAS_TO_KOKORO: dict[str, str] = {
    "en-US-AndrewMultilingualNeural": "am_michael",
    "en-US-BrianMultilingualNeural": "am_michael",
    "en-US-ChristopherNeural": "am_fenrir",
    "en-US-GuyNeural": "am_adam",
    "en-US-EricNeural": "am_adam",
    "en-US-Neural2-J": "am_michael",
    "en-US-Neural2-D": "am_adam",
    "en-GB-RyanNeural": "bm_george",
    "en-GB-Neural2-B": "bm_george",
    "en-US-AvaMultilingualNeural": "af_nova",
    "en-US-EmmaMultilingualNeural": "af_heart",
    "en-US-AriaNeural": "af_bella",
    "en-US-JennyNeural": "af_bella",
    "en-GB-SoniaNeural": "bf_emma",
    # Deepgram Aura cross-mapping
    "apollo": "am_michael",
    "orion": "am_fenrir",
    "arcas": "am_adam",
    "odysseus": "bm_george",
    "thalia": "af_nova",
    "athena": "af_heart",
    "luna": "af_bella",
}

_KOKORO_LOCK = threading.Lock()
_KOKORO_SINGLETON: tuple[str, object] | None = None


def resolve_kokoro_voice(requested_voice: str | None, default_voice: str = "am_michael") -> tuple[str, str]:
    """Map Edge/Google/Aura/Kokoro voice identifiers onto valid Kokoro voice + lang code."""
    raw = (requested_voice or "").strip()
    valid_ids = {v["id"]: v["lang"] for v in KOKORO_VOICE_CATALOG}
    if raw in valid_ids:
        return raw, valid_ids[raw]
    mapped = VOICE_ALIAS_TO_KOKORO.get(raw, default_voice)
    if mapped not in valid_ids:
        mapped = "am_michael"
    return mapped, valid_ids[mapped]


def _download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=180.0) as resp:
        resp.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in resp.iter_bytes(chunk_size=65536):
                if chunk:
                    f.write(chunk)
    tmp.replace(dest)


def ensure_kokoro_weights(cache_dir: str | Path) -> tuple[Path, Path]:
    """Ensure INT8 Kokoro ONNX weights (~88MB) and voices pack (~27MB) exist locally."""
    base = Path(cache_dir)
    if not base.is_absolute():
        base = Path.cwd() / base
    try:
        base.mkdir(parents=True, exist_ok=True)
    except Exception:
        base = Path(tempfile.gettempdir()) / "ytbat_kokoro"
        base.mkdir(parents=True, exist_ok=True)

    model_path = base / "kokoro-v1.0.int8.onnx"
    voices_path = base / "voices-v1.0.bin"

    if not model_path.exists() or model_path.stat().st_size < 10_000_000:
        logger.info("Downloading Kokoro-82M INT8 ONNX model (~88 MB) once into %s...", model_path)
        _download_file(KOKORO_MODEL_URL, model_path)
    if not voices_path.exists() or voices_path.stat().st_size < 5_000_000:
        logger.info("Downloading Kokoro voice embeddings pack (~27 MB) once into %s...", voices_path)
        _download_file(KOKORO_VOICES_URL, voices_path)
    return model_path, voices_path


def _get_kokoro_instance(cache_dir: str):
    global _KOKORO_SINGLETON
    with _KOKORO_LOCK:
        key = str(cache_dir)
        if _KOKORO_SINGLETON is not None and _KOKORO_SINGLETON[0] == key:
            return _KOKORO_SINGLETON[1]
        from kokoro_onnx import Kokoro

        model_path, voices_path = ensure_kokoro_weights(cache_dir)
        instance = Kokoro(str(model_path), str(voices_path))
        _KOKORO_SINGLETON = (key, instance)
        return instance


class KokoroTTSProvider:
    """$0.00 Unlimited Expressive Neural Studio Voice using open-weight Kokoro-82M ONNX."""

    provider_name = "kokoro_tts"
    is_mock = False

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model_name = "kokoro-82m-v1.0-int8"

    def synthesize(
        self,
        text: str,
        voice_name: str = "am_michael",
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ) -> VoiceGenResult:
        import soundfile as sf
        from app.providers.voice_edge import prepare_tts_narration_text

        voice_id, lang = resolve_kokoro_voice(voice_name, self.settings.kokoro_voice)
        self.model_name = f"kokoro-82m:{voice_id}"
        spoken_text = prepare_tts_narration_text(text)
        speed = max(0.75, min(1.30, float(speaking_rate or 1.0)))

        kokoro = _get_kokoro_instance(self.settings.kokoro_cache_dir)
        samples, sample_rate = kokoro.create(spoken_text, voice=voice_id, speed=speed, lang=lang)

        buf = io.BytesIO()
        sf.write(buf, samples, sample_rate, format="WAV", subtype="PCM_16")
        raw_wav = buf.getvalue()
        est_duration = max(0.5, len(samples) / float(sample_rate or 24000))

        # Resample cleanly to 48kHz PCM WAV (with optional slight pitch shift when configured)
        if shutil.which(self.settings.ffmpeg_bin):
            with tempfile.TemporaryDirectory(prefix="ytbat_kokoro_") as tmp:
                tmp_dir = Path(tmp)
                in_wav = tmp_dir / "raw.wav"
                out_wav = tmp_dir / "master.wav"
                in_wav.write_bytes(raw_wav)

                filters: list[str] = []
                # Slight natural warmth pitch shift only when user explicitly requested pitch offset != 0
                if abs(float(pitch or 0.0)) >= 0.4:
                    factor = max(0.90, min(1.10, 1.0 + (float(pitch) * 0.015)))
                    filters.append(f"asetrate={int(sample_rate * factor)},aresample=48000,atempo={1.0 / factor:.4f}")
                else:
                    filters.append("aresample=48000")
                filters.append("loudnorm=I=-16:TP=-1.5:LRA=9")

                subprocess.run(
                    [
                        self.settings.ffmpeg_bin,
                        "-y",
                        "-i",
                        str(in_wav),
                        "-af",
                        ",".join(filters),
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
                raw_wav = out_wav.read_bytes()

        return VoiceGenResult(
            audio_bytes=raw_wav,
            mime_type="audio/wav",
            character_count=len(spoken_text),
            duration_sec=est_duration,
            provider=self.provider_name,
            model=voice_id,
            is_mock=False,
        )
