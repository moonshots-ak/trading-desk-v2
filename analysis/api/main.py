from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from analysis.api.routes import collation, fundamental, health, sector, strategies, technical, workflow
from analysis.api.schemas import HealthResponse
from config.settings import settings
from data.db import init_db
from webhooks.tradingview import router as tradingview_router

logger = structlog.get_logger(__name__)

APP_VERSION = "0.1.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("tradingdesk.startup", version=APP_VERSION, env=settings.app_env)
    init_db()
    yield
    logger.info("tradingdesk.shutdown")


app = FastAPI(
    title="TradingDesk Analysis API",
    description="AI-driven Indian Stock Market analysis engine",
    version=APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs" if settings.is_development else None,
    redoc_url="/redoc" if settings.is_development else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://dashboard:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Routes ───────────────────────────────────────────────────────────────────
app.include_router(strategies.router, prefix="/api/v1")
app.include_router(technical.router, prefix="/api/v1")
app.include_router(fundamental.router, prefix="/api/v1")
app.include_router(sector.router, prefix="/api/v1")
app.include_router(collation.router, prefix="/api/v1")
app.include_router(health.router, prefix="/api/v1")
app.include_router(workflow.router, prefix="/api/v1")
app.include_router(tradingview_router, prefix="/webhooks")


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=APP_VERSION,
        timestamp=datetime.now(tz=timezone.utc),
    )
