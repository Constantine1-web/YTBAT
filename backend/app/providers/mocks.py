"""Deterministic zero-cost mock providers for automated testing and offline development."""

import io
import json
import math
import struct
from typing import Any
import wave
import zlib

from app.providers.interfaces import ImageGenResult, LLMResult, VideoGenResult, VoiceGenResult


def build_silent_wav(duration_sec: float = 2.0, sample_rate: int = 24000, freq_hz: float = 220.0) -> bytes:
    """Generate a valid PCM WAV audio buffer with subtle tone for deterministic audio tests."""
    buf = io.BytesIO()
    n_frames = max(1, int(duration_sec * sample_rate))
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_frames):
            val = int(1200 * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def build_minimal_png(width: int = 16, height: int = 16, color: tuple[int, int, int] = (17, 24, 39)) -> bytes:
    """Generate a standards-compliant RGB PNG buffer using stdlib zlib/struct."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_row = b"\x00" + bytes(color) * width
    idat = zlib.compress(raw_row * height, level=6)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


class MockLLMProvider:
    provider_name = "mock_gemini"
    model_name = "mock-gemini-flash"
    is_mock = True

    def generate(self, prompt: str, system_instruction: str = "", response_schema: Any = None) -> LLMResult:
        lower = (prompt + " " + system_instruction).lower()
        if "topic_suggestions" in lower or ("suggest" in lower and "ideas" in lower):
            payload = {
                "ideas": [
                    {
                        "title": "Why Deep-Sea Cables Survive Ocean Trenches",
                        "topic": "Engineering behind undersea fiber-optic cables",
                        "editorial_angle": "Contrast fragile glass fibers with extreme abyssal pressure armor.",
                        "audience_interest_score": 88.0,
                    },
                    {
                        "title": "How Atomic Clocks Prevent GPS Drift",
                        "topic": "Relativity and precision timekeeping in satellite navigation",
                        "editorial_angle": "Trace how microsecond drift turns into kilometer navigation errors.",
                        "audience_interest_score": 91.0,
                    },
                ]
            }
            return LLMResult(
                text=json.dumps(payload),
                parsed_json=payload,
                input_tokens=120,
                output_tokens=180,
                provider=self.provider_name,
                model=self.model_name,
                is_mock=True,
            )

        if "originality" in lower or "scorecard" in lower:
            payload = {
                "original_editorial_angle": 17.5,
                "research_quality": 22.0,
                "original_narration_commentary": 17.5,
                "storytelling": 13.0,
                "visual_audio_treatment": 8.5,
                "distinction_from_previous": 9.0,
                "verdict": "approved",
                "rationale": "Strong primary-source grounding with a distinct narrative framing.",
            }
            return LLMResult(
                text=json.dumps(payload),
                parsed_json=payload,
                input_tokens=200,
                output_tokens=140,
                provider=self.provider_name,
                model=self.model_name,
                is_mock=True,
            )

        if "storyboard" in lower or "task: storyboard" in lower:
            payload = {
                "creative_treatment": "Kinetic documentary pacing blending visual metaphors, map overlays, and crisp kinetic callouts.",
                "pacing_notes": "Tight 2-second visual hook followed by 4-7 second investigative visual beats.",
                "scenes": [
                    {
                        "scene_number": 1,
                        "duration_sec": 6.0,
                        "narrative_purpose": "Opening hook",
                        "visual_description": "Macro view of glowing fiber strands against dark ocean floor.",
                        "generation_prompt": "Vertical 9:16 cinematic macro of armored fiber-optic cable centered in middle vertical third on abyssal ocean floor, bioluminescent dust, dramatic rim lighting, no text.",
                        "camera_direction": "zoom_in",
                        "lighting": "deep ocean rim light",
                        "aspect_ratio": "9:16",
                        "narration_segment": "Ninety-eight percent of the internet travels along glass threads thinner than a human hair.",
                        "on_screen_text": "98% OF THE INTERNET",
                        "transition": "cut",
                        "visual_type": "ai_video",
                    },
                    {
                        "scene_number": 2,
                        "duration_sec": 7.0,
                        "narrative_purpose": "Context & scale",
                        "visual_description": "Animated transoceanic route map tracing coastal landing stations.",
                        "generation_prompt": "Vertical 9:16 minimalist dark bathymetric world map centered in middle frame highlighting glowing transatlantic cable lines, clean editorial look, no words.",
                        "camera_direction": "pan_right",
                        "lighting": "clean HUD studio lighting",
                        "aspect_ratio": "9:16",
                        "narration_segment": "Across jagged underwater trenches, those cables endure crushing pressure and shark curiosity.",
                        "on_screen_text": "8,000 METERS DEEP",
                        "transition": "crossfade",
                        "visual_type": "animated_map",
                    },
                    {
                        "scene_number": 3,
                        "duration_sec": 7.0,
                        "narrative_purpose": "Technical mechanism",
                        "visual_description": "Cross-section diagram showing steel wire, copper sheath, and silica core.",
                        "generation_prompt": "Vertical 9:16 technical cross-section illustration of submarine cable layers centered cleanly: polyethylene, copper conductor, steel armor, optical core, zero text.",
                        "camera_direction": "tilt_up",
                        "lighting": "clean technical studio light",
                        "aspect_ratio": "9:16",
                        "narration_segment": "Engineers wrap hair-thin silica inside copper power sleeves and high-tensile steel armor.",
                        "on_screen_text": "STEEL + COPPER + SILICA",
                        "transition": "slide_left",
                        "visual_type": "data_viz",
                    },
                    {
                        "scene_number": 4,
                        "duration_sec": 7.0,
                        "narrative_purpose": "Memorable conclusion",
                        "visual_description": "Cable ship winch deploying line at twilight.",
                        "generation_prompt": "Vertical 9:16 moody documentary shot of ocean cable-laying vessel stern at dusk centered in frame, crisp spray, natural film grain, no text.",
                        "camera_direction": "zoom_out",
                        "lighting": "twilight natural",
                        "aspect_ratio": "9:16",
                        "narration_segment": "Every message you send crosses an engineered lifeline built to survive the planet's harshest frontier.",
                        "on_screen_text": "ENGINEERED LIFELINE",
                        "transition": "fade_black",
                        "visual_type": "ai_image",
                    },
                ],
            }
            return LLMResult(
                text=json.dumps(payload),
                parsed_json=payload,
                input_tokens=260,
                output_tokens=420,
                provider=self.provider_name,
                model=self.model_name,
                is_mock=True,
            )

        if "task: script" in lower or "script narration" in lower:
            payload = {
                "hook": "Ninety-eight percent of the internet travels along glass threads thinner than a human hair.",
                "context": "Across jagged underwater trenches, those cables endure crushing pressure and shifting tectonic plates.",
                "development": "Instead of fragile bare fibers, engineers wrap silica cores inside copper power sleeves and high-tensile steel armor.",
                "supporting_facts": "According to documented submarine cable surveys, repeaters spaced every 60 kilometers boost laser pulses using sea-level power feeds.",
                "conclusion": "Every message you send crosses an engineered lifeline built to survive the planet's harshest frontier.",
                "scene_allocations": [
                    {"beat": "hook", "text": "Ninety-eight percent of the internet travels along glass threads thinner than a human hair.", "est_sec": 6.0},
                    {"beat": "context", "text": "Across jagged underwater trenches, those cables endure crushing pressure and shifting tectonic plates.", "est_sec": 10.0},
                    {"beat": "development", "text": "Instead of fragile bare fibers, engineers wrap silica cores inside copper power sleeves and high-tensile steel armor.", "est_sec": 12.0},
                    {"beat": "supporting_facts", "text": "According to documented submarine cable surveys, repeaters spaced every 60 kilometers boost laser pulses using sea-level power feeds.", "est_sec": 11.0},
                    {"beat": "conclusion", "text": "Every message you send crosses an engineered lifeline built to survive the planet's harshest frontier.", "est_sec": 9.0},
                ],
                "on_screen_text": ["98% OF THE INTERNET", "8,000 METERS DEEP", "STEEL + COPPER + SILICA", "ENGINEERED LIFELINE"],
                "pronunciation_notes": [{"term": "silica", "guide": "SIL-ih-kuh"}],
                "estimated_duration_sec": 48.0,
                "proposed_youtube_title": "How Hair-Thin Ocean Cables Carry 98% of the Internet",
                "proposed_tags": ["engineering", "submarine cables", "internet", "shorts", "documentary"],
                "music_mood_query": "electronic ambient",
            }
            return LLMResult(
                text=json.dumps(payload),
                parsed_json=payload,
                input_tokens=220,
                output_tokens=260,
                provider=self.provider_name,
                model=self.model_name,
                is_mock=True,
            )

        return LLMResult(
            text="Mock LLM structured response.",
            parsed_json={"summary": "Mock LLM response"},
            input_tokens=50,
            output_tokens=40,
            provider=self.provider_name,
            model=self.model_name,
            is_mock=True,
        )


class MockVideoProvider:
    provider_name = "mock_video"
    model_name = "mock-video-v1"
    is_mock = True

    def submit_generation(
        self,
        prompt: str,
        duration_sec: int,
        aspect_ratio: str = "9:16",
        resolution: str = "720p",
        negative_prompt: str = "",
        reference_image_bytes: bytes | None = None,
    ) -> VideoGenResult:
        return VideoGenResult(
            external_operation_id="mock-op-1",
            status="completed",
            local_bytes=b"MOCK_MP4_PAYLOAD:" + prompt[:64].encode("utf-8"),
            duration_sec=float(duration_sec),
            width=1080,
            height=1920,
            provider=self.provider_name,
            model=self.model_name,
            is_mock=True,
        )

    def poll_generation(self, operation_id: str) -> VideoGenResult:
        return VideoGenResult(
            external_operation_id=operation_id,
            status="completed",
            local_bytes=b"MOCK_MP4_PAYLOAD",
            duration_sec=6.0,
            provider=self.provider_name,
            model=self.model_name,
            is_mock=True,
        )


class MockImageProvider:
    provider_name = "mock_image"
    model_name = "mock-image-v1"
    is_mock = True

    def generate_image(self, prompt: str, aspect_ratio: str = "9:16") -> ImageGenResult:
        return ImageGenResult(
            image_bytes=build_minimal_png(),
            mime_type="image/png",
            width=1080,
            height=1920,
            provider=self.provider_name,
            model=self.model_name,
            is_mock=True,
        )


class MockVoiceProvider:
    provider_name = "mock_tts"
    model_name = "mock-neural2"
    is_mock = True

    def synthesize(
        self,
        text: str,
        voice_name: str = "en-US-Neural2-J",
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ) -> VoiceGenResult:
        est_duration = max(2.0, len(text.split()) / 2.6)
        wav = build_silent_wav(duration_sec=min(est_duration, 6.0))
        return VoiceGenResult(
            audio_bytes=wav,
            mime_type="audio/wav",
            character_count=len(text),
            duration_sec=est_duration,
            provider=self.provider_name,
            model=voice_name,
            is_mock=True,
        )
