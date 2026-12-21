"""Manual live integration smoke test — NEVER runs automatically and requires --confirm-spend."""

import argparse
import sys

from app.config import get_settings
from app.providers.factory import get_llm_provider


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Explicit owner-triggered manual integration check against live Google APIs."
    )
    parser.add_argument(
        "--confirm-spend",
        action="store_true",
        help="Required explicit confirmation before making any live API call.",
    )
    args = parser.parse_args()

    if not args.confirm_spend:
        print("Refusing to call live APIs without --confirm-spend.", file=sys.stderr)
        return 2

    settings = get_settings()
    if not settings.allow_paid_api_calls:
        print("ALLOW_PAID_API_CALLS=false; enable explicitly in .env to run live check.", file=sys.stderr)
        return 3

    llm = get_llm_provider(settings=settings, use_mock=False)
    res = llm.generate("Reply with JSON: {\"status\": \"ok\"}", response_schema={"type": "object"})
    print(f"Live Gemini check succeeded ({res.model}): {res.text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
