"""Google Veo 3.1 GA video generation adapter with async operation polling."""

from google import genai
from google.genai import types

from app.config import Settings, get_settings
from app.providers.interfaces import VideoGenResult


class VertexVeoVideoProvider:
    """Adapter for GA Veo 3.1 models (e.g., veo-3.1-generate-001).

    Legacy veo-3.1-*-preview endpoints were retired Oct 22, 2026 and are never used.
    Supports 4, 6, or 8 second durations and 9:16 portrait aspect ratio.
    """

    provider_name = "google_veo"
    is_mock = False

    def __init__(self, model_name: str | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model_name = model_name or "veo-3.1-generate-001"
        if self.settings.google_cloud_project:
            self.client = genai.Client(
                vertexai=True,
                project=self.settings.google_cloud_project,
                location=self.settings.google_cloud_location,
            )
        elif self.settings.google_api_key:
            self.client = genai.Client(api_key=self.settings.google_api_key)
        else:
            raise RuntimeError("GOOGLE_CLOUD_PROJECT or GOOGLE_API_KEY is required for VertexVeoVideoProvider.")

    def submit_generation(
        self,
        prompt: str,
        duration_sec: int,
        aspect_ratio: str = "9:16",
        resolution: str = "720p",
        negative_prompt: str = "",
        reference_image_bytes: bytes | None = None,
    ) -> VideoGenResult:
        # Snap to nearest supported Veo 3.1 clip duration (4, 6, or 8s)
        allowed = (4, 6, 8)
        snapped = min(allowed, key=lambda d: abs(d - duration_sec))
        config = types.GenerateVideosConfig(
            aspect_ratio=aspect_ratio,
            resolution=resolution,
            duration_seconds=snapped,
            negative_prompt=negative_prompt or None,
        )
        operation = self.client.models.generate_videos(
            model=self.model_name,
            prompt=prompt,
            config=config,
        )
        op_name = str(getattr(operation, "name", operation))
        return VideoGenResult(
            external_operation_id=op_name,
            status="submitted",
            duration_sec=float(snapped),
            provider=self.provider_name,
            model=self.model_name,
            is_mock=False,
        )

    def poll_generation(self, operation_id: str) -> VideoGenResult:
        op = types.GenerateVideosOperation(name=operation_id)
        operation = self.client.operations.get(op)
        if not getattr(operation, "done", False):
            return VideoGenResult(
                external_operation_id=operation_id,
                status="polling",
                provider=self.provider_name,
                model=self.model_name,
                is_mock=False,
            )

        if getattr(operation, "error", None):
            return VideoGenResult(
                external_operation_id=operation_id,
                status="failed",
                provider=self.provider_name,
                model=self.model_name,
                error_message=str(operation.error),
                is_mock=False,
            )

        generated = operation.response.generated_videos[0]
        video_bytes = self.client.files.download(file=generated.video)
        return VideoGenResult(
            external_operation_id=operation_id,
            status="completed",
            local_bytes=video_bytes,
            provider=self.provider_name,
            model=self.model_name,
            is_mock=False,
        )
