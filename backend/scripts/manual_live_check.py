"""Manual live integration smoke test — NEVER runs automatically.

Supports:
  --free-tier-check : Tests zero-cost ($0) providers (Edge TTS + configured free-tier LLM).
  --confirm-spend   : Tests paid Gemini calls when ALLOW_PAID_API_CALLS=true.
"""

import argparse
import sys

from app.config import get_settings
from app.providers.factory import get_llm_provider, get_voice_provider


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Explicit owner-triggered manual integration check against external providers."
    )
    parser.add_argument(
        "--confirm-spend",
        action="store_true",
        help="Required explicit confirmation before making any billable API call.",
    )
    parser.add_argument(
        "--free-tier-check",
        action="store_true",
        help="Verify zero-cost ($0) Edge TTS and configured free-tier LLM.",
    )
    args = parser.parse_args()

    settings = get_settings()

    if args.free_tier_check:
        print("1. Testing $0 Voice Provider:", settings.voice_provider)
        voice = get_voice_provider(settings=settings, use_mock=False)
        vres = voice.synthesize("Zero cost production check succeeded.")
        print(f"   Voice OK ({voice.provider_name}/{vres.model}): {len(vres.audio_bytes)} bytes ({vres.mime_type})")

        print("2. Testing configured LLM Provider:", settings.llm_provider)
        llm = get_llm_provider(settings=settings, use_mock=False)
        lres = llm.generate('Reply with JSON: {"status": "ok"}', response_schema={"type": "object"})
        print(f"   LLM OK ({lres.provider}/{lres.model}): {lres.text}")
        return 0

    if not args.confirm_spend:
        print("Refusing to call live APIs without --confirm-spend or --free-tier-check.", file=sys.stderr)
        return 2

    if not settings.allow_paid_api_calls:
        print("ALLOW_PAID_API_CALLS=false; enable explicitly in .env to run billable live check.", file=sys.stderr)
        return 3

    llm = get_llm_provider(settings=settings, use_mock=False)
    res = llm.generate('Reply with JSON: {"status": "ok"}', response_schema={"type": "object"})
    print(f"Live LLM check succeeded ({res.model}): {res.text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
