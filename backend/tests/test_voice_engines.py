"""Tests for expressive free AI voice suite: Kokoro-82M, Cloudflare Aura-2, ElevenLabs Free, Edge voice-lock & Beat Prosody."""

import io
import math
import shutil
import struct
import uuid
import wave
from unittest.mock import MagicMock, patch

import pytest

from app.config import Settings
from app.db.models import ScriptVersion
from app.providers.cloudflare_creds import get_elevenlabs_api_key, save_elevenlabs_api_key
from app.providers.factory import ResilientVoiceProvider, get_voice_provider
from app.providers.interfaces import VoiceGenResult
from app.providers.voice_cloudflare import CloudflareAuraTTSProvider, resolve_aura_speaker
from app.providers.voice_edge import EdgeTTSProvider, resolve_edge_voice
from app.providers.voice_elevenlabs import ElevenLabsFreeTTSProvider, resolve_elevenlabs_voice_id
from app.providers.voice_kokoro import KokoroTTSProvider, resolve_kokoro_voice
from app.workers.audio_worker import synthesize_expressive_narration


def _make_tone_wav_bytes(freq_hz: float = 330.0, dur_sec: float = 0.6, sr: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = int(dur_sec * sr)
        raw = b"".join(
            struct.pack("<h", int(12000 * math.sin(2.0 * math.pi * freq_hz * (i / sr))))
            for i in range(frames)
        )
        wf.writeframes(raw)
    return buf.getvalue()


def test_cross_provider_voice_mapping_stays_consistent():
    v_kok, lang = resolve_kokoro_voice("en-US-AndrewMultilingualNeural")
    assert v_kok == "am_michael"
    assert lang == "en-us"
    assert resolve_kokoro_voice("bm_george") == ("bm_george", "en-gb")

    assert resolve_aura_speaker("am_michael") == "apollo"
    assert resolve_aura_speaker("en-US-ChristopherNeural") == "orion"
    assert resolve_edge_voice("am_michael") == "en-US-AndrewMultilingualNeural"
    assert resolve_elevenlabs_voice_id("am_adam") == "pNInz6obpgDQGcFmaJgB"


def test_kokoro_provider_synthesizes_48khz_wav_with_mocked_onnx():
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")

    fake_kokoro = MagicMock()
    # 0.5s numpy-free float array list
    samples = [0.2 * math.sin(2.0 * math.pi * 220.0 * (i / 24000.0)) for i in range(12000)]
    fake_kokoro.create.return_value = (samples, 24000)

    prov = KokoroTTSProvider(Settings(kokoro_cache_dir="/tmp/kokoro_test_cache"))
    with patch("app.providers.voice_kokoro._get_kokoro_instance", return_value=fake_kokoro):
        res = prov.synthesize(
            text="Every modern airplane window is rounded for a life-saving engineering reason.",
            voice_name="en-US-AndrewMultilingualNeural",
            speaking_rate=1.04,
            pitch=0.0,
        )
    assert res.provider == "kokoro_tts"
    assert res.model == "am_michael"
    assert res.mime_type == "audio/wav"
    assert res.audio_bytes.startswith(b"RIFF")
    fake_kokoro.create.assert_called_once()
    assert fake_kokoro.create.call_args.kwargs["voice"] == "am_michael"


def test_cloudflare_aura_and_elevenlabs_providers_handle_api_audio():
    fake_wav = _make_tone_wav_bytes()

    cf_resp = MagicMock()
    cf_resp.status_code = 200
    cf_resp.content = fake_wav
    cf = CloudflareAuraTTSProvider(account_id_override="acct123", api_token_override="tok123")
    with patch("app.providers.voice_cloudflare.httpx.post", return_value=cf_resp) as m_post:
        res_cf = cf.synthesize("Look closely at 1954 aviation disasters.", voice_name="am_fenrir")
    assert res_cf.provider == "cloudflare_aura"
    assert res_cf.model == "orion"
    assert m_post.call_args.kwargs["json"]["speaker"] == "orion"

    el_resp = MagicMock()
    el_resp.status_code = 200
    el_resp.content = fake_wav
    el = ElevenLabsFreeTTSProvider(api_key_override="xi_secret_free_key")
    with patch("app.providers.voice_elevenlabs.httpx.post", return_value=el_resp) as m_el:
        res_el = el.synthesize("Wait — why did square windows shatter?", voice_name="am_adam")
    assert res_el.provider == "elevenlabs_free"
    assert "pNInz6obpgDQGcFmaJgB" in m_el.call_args.args[0]


def test_edge_tts_retries_locked_voice_before_same_family_fallback():
    prov = EdgeTTSProvider(Settings())
    attempted: list[str] = []

    async def _fake_synth(self, text, voice, rate, pitch, out_mp3):
        attempted.append(voice)
        if len(attempted) < 3:
            raise RuntimeError("Transient WS 1006")
        out_mp3.write_bytes(_make_tone_wav_bytes())

    with (
        patch.object(EdgeTTSProvider, "_synthesize_mp3", _fake_synth),
        patch("time.sleep", return_value=None),
    ):
        res = prov.synthesize("Look closely at the window shape.", voice_name="en-US-AndrewMultilingualNeural")
    assert attempted == [
        "en-US-AndrewMultilingualNeural",
        "en-US-AndrewMultilingualNeural",
        "en-US-AndrewMultilingualNeural",
    ]
    assert res.model == "en-US-AndrewMultilingualNeural"


def test_beat_by_beat_prosody_modulates_beats_and_locks_single_speaker():
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")

    wav_sample = _make_tone_wav_bytes()
    primary = MagicMock()
    primary.provider_name = "kokoro_tts"
    primary.model_name = "am_michael"
    primary.is_mock = False
    rates_seen: list[float] = []
    voices_seen: list[str] = []

    def _synth(text, voice_name, speaking_rate=1.0, pitch=0.0):
        rates_seen.append(round(speaking_rate, 3))
        voices_seen.append(voice_name)
        return VoiceGenResult(
            audio_bytes=wav_sample,
            mime_type="audio/wav",
            character_count=len(text),
            duration_sec=0.6,
            provider="kokoro_tts",
            model=voice_name,
            is_mock=False,
        )

    primary.synthesize.side_effect = _synth
    backup = MagicMock()
    backup.provider_name = "edge_tts"
    wrapper = ResilientVoiceProvider([primary, backup])

    script = ScriptVersion(
        owner_user_id=uuid.uuid4(),
        production_id=uuid.uuid4(),
        version_number=1,
        hook="Wait — why are airplane windows never square?",
        context="In 1954, two sleek passenger jets tore apart mid-air.",
        development="Cabins pressurize at high altitude like an inflated balloon.",
        supporting_facts="Engineers proved sharp corners concentrate metal fatigue threefold.",
        conclusion="That is why every modern window is softly curved today.",
        full_narration="Wait — why are airplane windows never square?",
    )

    res, meta = synthesize_expressive_narration(
        provider=wrapper,
        script=script,
        voice_name="am_michael",
        speaking_rate=1.0,
        pitch=0.0,
        pronunciation_notes=None,
        ffmpeg_bin="ffmpeg",
    )
    assert meta["mode"] == "expressive_beat_prosody"
    assert meta["beats"] == 5
    assert meta["locked_provider"] == "kokoro_tts"
    assert len(rates_seen) == 5
    # Hook is faster than baseline, conclusion slower than baseline
    assert rates_seen[0] > rates_seen[1] > rates_seen[-1]
    assert set(voices_seen) == {"am_michael"}
    assert res.audio_bytes.startswith(b"RIFF")
    backup.synthesize.assert_not_called()


def test_elevenlabs_key_encrypted_persistence_and_factory_selection(db_session):
    from cryptography.fernet import Fernet

    owner_id = uuid.uuid4()
    cfg = Settings(token_encryption_key=Fernet.generate_key().decode("ascii"), voice_provider="kokoro_tts")
    save_elevenlabs_api_key(db_session, owner_id, "xi_test_key_12345", settings=cfg)
    assert get_elevenlabs_api_key(db_session, owner_id, cfg) == "xi_test_key_12345"

    prov = get_voice_provider(
        settings=cfg,
        use_mock=False,
        provider_override="elevenlabs_free",
        db=db_session,
        owner_user_id=owner_id,
    )
    assert prov.provider_name == "elevenlabs_free"
