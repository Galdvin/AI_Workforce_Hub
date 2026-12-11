"""FastAPI application entrypoint with security headers, correlation IDs, rate limiting, and WebSockets."""
from __future__ import annotations

import time
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agents.base.registry import agent_registry
from app.agents.data_cleaning.agent import DataCleaningAgent
from app.agents.scraper_monitoring.agent import ScraperMonitoringAgent
from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.logging import configure_logging, correlation_id_ctx, get_logger
from app.events.ws_manager import ws_manager
from app.scheduler.engine import start_scheduler, stop_scheduler
from app.services.seed_service import seed_initial_data
import app.models  # noqa: F401

configure_logging()
logger = get_logger(__name__)

# Simple sliding-window per-IP rate limiter
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)


def init_app_state() -> None:
    """Register agents, create tables if needed, sync agent registry, and seed defaults."""
    Base.metadata.create_all(bind=engine)
    if not agent_registry.get("agent-data-cleaning"):
        agent_registry.register(DataCleaningAgent())
    if not agent_registry.get("agent-scraper-monitoring"):
        agent_registry.register(ScraperMonitoringAgent())

    db = SessionLocal()
    try:
        seed_initial_data(db)
        agent_registry.sync_to_database(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_app_state()
    settings = get_settings()
    if settings.app_env != "test":
        start_scheduler()
    logger.info("AI Workforce Hub API started", extra={"event_type": "system.startup"})
    try:
        yield
    finally:
        stop_scheduler()
        logger.info("AI Workforce Hub API stopped", extra={"event_type": "system.shutdown"})


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Enterprise AI Operations Command Center for Data Cleaning & Scraper Monitoring",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Correlation-ID", "X-Webhook-Secret"],
    )

    @app.middleware("http")
    async def correlation_security_and_ratelimit(request: Request, call_next):
        corr_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        token = correlation_id_ctx.set(corr_id)

        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = [t for t in _RATE_BUCKETS[client_ip] if now - t < 60.0]
        bucket.append(now)
        _RATE_BUCKETS[client_ip] = bucket
        if len(bucket) > 600 and settings.app_env != "test":
            correlation_id_ctx.reset(token)
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})

        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = corr_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            return response
        finally:
            correlation_id_ctx.reset(token)

    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    @app.websocket("/ws/live")
    async def websocket_live(websocket: WebSocket):
        await ws_manager.connect(websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket)

    return app


app = create_app()
