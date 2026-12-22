"""Unified google-genai client builder supporting AI Studio keys and Vertex AI Express Mode (AQ.) keys."""

from typing import Any

from google import genai

from app.config import Settings, get_settings


def is_vertex_express_key(api_key: str) -> bool:
    """Vertex AI Express Mode API keys use the 'AQ.' prefix."""
    return api_key.strip().startswith("AQ.")


def build_genai_client(
    settings: Settings | None = None,
    *,
    http_options: dict[str, Any] | None = None,
    prefer_vertex_project: bool = False,
) -> genai.Client:
    """Build a google.genai.Client matching the configured credential type."""
    cfg = settings or get_settings()
    kwargs: dict[str, Any] = {}
    if http_options:
        kwargs["http_options"] = http_options

    api_key = cfg.google_api_key.strip()
    use_vertex_flag = cfg.google_genai_use_vertexai.lower()

    if api_key:
        use_vertex = (
            True
            if use_vertex_flag == "true"
            else False
            if use_vertex_flag == "false"
            else is_vertex_express_key(api_key)
        )
        if use_vertex:
            return genai.Client(vertexai=True, api_key=api_key, **kwargs)
        return genai.Client(api_key=api_key, **kwargs)

    if prefer_vertex_project and cfg.google_cloud_project:
        return genai.Client(
            vertexai=True,
            project=cfg.google_cloud_project,
            location=cfg.google_cloud_location,
            **kwargs,
        )

    raise RuntimeError("GOOGLE_API_KEY (or GOOGLE_CLOUD_PROJECT for Vertex ADC) is required.")
