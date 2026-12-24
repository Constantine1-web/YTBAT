"""API v1 router aggregating all studio endpoints."""

from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    assets,
    autopilot,
    billing,
    channel,
    health,
    ideas,
    productions,
    reviews,
    youtube,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(channel.router)
api_router.include_router(autopilot.router)
api_router.include_router(ideas.router)
api_router.include_router(productions.router)
api_router.include_router(reviews.router)
api_router.include_router(youtube.router)
api_router.include_router(billing.router)
api_router.include_router(assets.router)
api_router.include_router(analytics.router)
