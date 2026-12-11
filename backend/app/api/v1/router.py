"""Aggregate API v1 router."""
from fastapi import APIRouter

from app.api.v1.agents import router as agents_router
from app.api.v1.auth import router as auth_router
from app.api.v1.cleaning import router as cleaning_router
from app.api.v1.incidents import router as incidents_router
from app.api.v1.reports_admin import admin_router, health_router, reports_router, webhooks_router
from app.api.v1.scrapers import router as scrapers_router
from app.api.v1.validation_reviews import reviews_router, validation_router

api_v1_router = APIRouter()
api_v1_router.include_router(auth_router)
api_v1_router.include_router(agents_router)
api_v1_router.include_router(cleaning_router)
api_v1_router.include_router(validation_router)
api_v1_router.include_router(reviews_router)
api_v1_router.include_router(scrapers_router)
api_v1_router.include_router(incidents_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(webhooks_router)
api_v1_router.include_router(admin_router)
api_v1_router.include_router(health_router)
