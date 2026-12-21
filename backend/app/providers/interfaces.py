"""Provider abstraction protocols (LLM, Video, Image, Voice, Storage, Stock)."""

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMResult:
    text: str
    parsed_json: dict[str, Any] | list[Any] | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    provider: str = "google_gemini"
    model: str = ""
    is_mock: bool = False


@dataclass(frozen=True)
class VideoGenResult:
    external_operation_id: str
    status: str  # submitted | polling | completed | failed
    local_bytes: bytes | None = None
    mime_type: str = "video/mp4"
    duration_sec: float = 0.0
    width: int = 1080
    height: int = 1920
    provider: str = ""
    model: str = ""
    error_message: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    is_mock: bool = False


@dataclass(frozen=True)
class ImageGenResult:
    image_bytes: bytes
    mime_type: str = "image/png"
    width: int = 1080
    height: int = 1920
    provider: str = ""
    model: str = ""
    is_mock: bool = False


@dataclass(frozen=True)
class VoiceGenResult:
    audio_bytes: bytes
    mime_type: str = "audio/wav"
    character_count: int = 0
    duration_sec: float = 0.0
    provider: str = ""
    model: str = ""
    is_mock: bool = False


class LLMProvider(Protocol):
    provider_name: str
    model_name: str
    is_mock: bool

    def generate(self, prompt: str, system_instruction: str = "", response_schema: dict | None = None) -> LLMResult:
        ...


class VideoGenerationProvider(Protocol):
    provider_name: str
    model_name: str
    is_mock: bool

    def submit_generation(
        self,
        prompt: str,
        duration_sec: int,
        aspect_ratio: str = "9:16",
        resolution: str = "720p",
        negative_prompt: str = "",
        reference_image_bytes: bytes | None = None,
    ) -> VideoGenResult:
        ...

    def poll_generation(self, operation_id: str) -> VideoGenResult:
        ...


class ImageGenerationProvider(Protocol):
    provider_name: str
    model_name: str
    is_mock: bool

    def generate_image(self, prompt: str, aspect_ratio: str = "9:16") -> ImageGenResult:
        ...


class VoiceProvider(Protocol):
    provider_name: str
    model_name: str
    is_mock: bool

    def synthesize(
        self,
        text: str,
        voice_name: str = "en-US-Neural2-J",
        speaking_rate: float = 1.0,
        pitch: float = 0.0,
    ) -> VoiceGenResult:
        ...


class StorageProvider(Protocol):
    backend_name: str

    def save_bytes(self, storage_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        ...

    def read_bytes(self, storage_key: str) -> bytes:
        ...

    def get_local_path(self, storage_key: str) -> str:
        ...

    def delete(self, storage_key: str) -> bool:
        ...

    def exists(self, storage_key: str) -> bool:
        ...
