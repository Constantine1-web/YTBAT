"""Google Gemini Omni video generation adapter (v1beta Interactions API)."""

import base64

from google import genai

from app.config import Settings, get_settings
from app.providers.interfaces import VideoGenResult


class GeminiOmniVideoProvider:
    """Video generation using Gemini Omni Flash via the v1beta Interactions API.

    Verified Dec 2026 specs:
    - Model ID (configurable): gemini-omni-1.2-flash
    - API version: v1beta
    - Supported aspect ratios: '9:16', '16:9'
    - Duration strings: '3s' to '15s'
    - Resolutions: '360p', '720p', '1080p', '4k'
    """

    provider_name = "google_omni"
    is_mock = False

    def __init__(self, model_name: str | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model_name = model_name or self.settings.video_model or "gemini-omni-1.2-flash"
        if not self.settings.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY is required for GeminiOmniVideoProvider.")
        self.client = genai.Client(
            api_key=self.settings.google_api_key,
            http_options={"api_version": "v1beta"},
        )

    def submit_generation(
        self,
        prompt: str,
        duration_sec: int,
        aspect_ratio: str = "9:16",
        resolution: str = "720p",
        negative_prompt: str = "",
        reference_image_bytes: bytes | None = None,
    ) -> VideoGenResult:
        clamped_sec = max(3, min(15, int(duration_sec)))
        full_prompt = prompt if not negative_prompt else f"{prompt}\nAvoid: {negative_prompt}"

        interaction = self.client.interactions.create(
            model=self.model_name,
            input=full_prompt,
            response_format={
                "type": "video",
                "aspect_ratio": aspect_ratio,
                "duration": f"{clamped_sec}s",
                "resolution": resolution,
            },
        )
        op_id = str(getattr(interaction, "id", "omni-interaction"))
        output_video = getattr(interaction, "output_video", None)
        if output_video is not None and getattr(output_video, "data", None):
            video_bytes = base64.b64decode(output_video.data)
            return VideoGenResult(
                external_operation_id=op_id,
                status="completed",
                local_bytes=video_bytes,
                duration_sec=float(clamped_sec),
                width=720 if resolution == "720p" else 1080,
                height=1280 if resolution == "720p" else 1920,
                provider=self.provider_name,
                model=self.model_name,
                is_mock=False,
            )

        return VideoGenResult(
            external_operation_id=op_id,
            status="polling",
            duration_sec=float(clamped_sec),
            provider=self.provider_name,
            model=self.model_name,
            is_mock=False,
        )

    def poll_generation(self, operation_id: str) -> VideoGenResult:
        interaction = self.client.interactions.get(operation_id)
        status_val = str(getattr(interaction, "status", "polling")).lower()
        output_video = getattr(interaction, "output_video", None)
        if output_video is not None and getattr(output_video, "data", None):
            return VideoGenResult(
                external_operation_id=operation_id,
                status="completed",
                local_bytes=base64.b64decode(output_video.data),
                provider=self.provider_name,
                model=self.model_name,
                is_mock=False,
            )
        if status_val in {"failed", "error", "cancelled"}:
            return VideoGenResult(
                external_operation_id=operation_id,
                status="failed",
                provider=self.provider_name,
                model=self.model_name,
                error_message=f"Interaction {operation_id} ended with status '{status_val}'.",
                is_mock=False,
            )
        return VideoGenResult(
            external_operation_id=operation_id,
            status="polling",
            provider=self.provider_name,
            model=self.model_name,
            is_mock=False,
        )
