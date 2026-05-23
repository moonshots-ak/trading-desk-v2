from __future__ import annotations

import asyncio
import shutil
import subprocess
import time
from datetime import datetime, timezone
from typing import Any, Literal

import httpx
import structlog
from fastapi import APIRouter
from pydantic import BaseModel

from config.settings import DataProvider, LLMProvider, settings

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/health", tags=["health"])

ServiceStatus = Literal["ok", "error", "not_configured", "skipped"]


class ServiceCheck(BaseModel):
    name: str
    category: str                        # llm | data | memory | messaging | infra
    status: ServiceStatus
    message: str
    latency_ms: float | None = None
    detail: dict[str, Any] | None = None


class FullHealthResponse(BaseModel):
    overall: Literal["healthy", "degraded", "unhealthy"]
    healthy_count: int
    total_count: int
    services: list[ServiceCheck]
    checked_at: datetime


# ─── Individual service checks ────────────────────────────────────────────────

async def _check_database() -> ServiceCheck:
    name, category = "SQLite Database", "infra"
    try:
        from sqlalchemy import text
        from data.db import engine

        t0 = time.monotonic()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        ms = (time.monotonic() - t0) * 1000

        return ServiceCheck(name=name, category=category, status="ok",
                            message=f"Connected — {settings.database_url}", latency_ms=round(ms, 1))
    except Exception as exc:
        return ServiceCheck(name=name, category=category, status="error", message=str(exc)[:120])


async def _check_lancedb() -> ServiceCheck:
    name, category = "LanceDB (Vector Memory)", "memory"
    try:
        from memory.embeddings import list_tables

        t0 = time.monotonic()
        tables = list_tables()
        ms = (time.monotonic() - t0) * 1000

        return ServiceCheck(name=name, category=category, status="ok",
                            message=f"{len(tables)} table(s): {', '.join(tables) or 'none yet'}",
                            latency_ms=round(ms, 1),
                            detail={"path": settings.lancedb_path})
    except Exception as exc:
        return ServiceCheck(name=name, category=category, status="error",
                            message=f"Cannot open LanceDB at {settings.lancedb_path} ({str(exc)[:100]})")


async def _check_gemini() -> ServiceCheck:
    name, category = "Gemini Pro (Google AI)", "llm"
    if not settings.gemini_api_key:
        return ServiceCheck(name=name, category=category, status="not_configured",
                            message="GEMINI_API_KEY not set in .env")
    try:
        import litellm
        t0 = time.monotonic()
        resp = await asyncio.wait_for(
            litellm.acompletion(
                model="gemini/gemini-1.5-flash",
                messages=[{"role": "user", "content": "Reply with the single word: OK"}],
                max_tokens=5,
                api_key=settings.gemini_api_key,
            ),
            timeout=15,
        )
        ms = (time.monotonic() - t0) * 1000
        reply = resp.choices[0].message.content or ""
        return ServiceCheck(name=name, category=category, status="ok",
                            message=f"Connected — model responded: '{reply.strip()}'",
                            latency_ms=round(ms, 1),
                            detail={"model": "gemini/gemini-1.5-flash"})
    except asyncio.TimeoutError:
        return ServiceCheck(name=name, category=category, status="error",
                            message="Timeout after 15 s — check API key or quota")
    except Exception as exc:
        return ServiceCheck(name=name, category=category, status="error", message=str(exc)[:120])


async def _check_claude() -> ServiceCheck:
    name, category = "Claude (Anthropic)", "llm"
    if not settings.anthropic_api_key:
        return ServiceCheck(name=name, category=category, status="not_configured",
                            message="ANTHROPIC_API_KEY not set in .env")
    try:
        import litellm
        t0 = time.monotonic()
        resp = await asyncio.wait_for(
            litellm.acompletion(
                model="anthropic/claude-3-haiku-20240307",
                messages=[{"role": "user", "content": "Reply with the single word: OK"}],
                max_tokens=5,
                api_key=settings.anthropic_api_key,
            ),
            timeout=15,
        )
        ms = (time.monotonic() - t0) * 1000
        reply = resp.choices[0].message.content or ""
        return ServiceCheck(name=name, category=category, status="ok",
                            message=f"Connected — model responded: '{reply.strip()}'",
                            latency_ms=round(ms, 1),
                            detail={"model": "anthropic/claude-3-haiku-20240307"})
    except asyncio.TimeoutError:
        return ServiceCheck(name=name, category=category, status="error",
                            message="Timeout after 15 s — check API key or quota")
    except Exception as exc:
        return ServiceCheck(name=name, category=category, status="error", message=str(exc)[:120])


async def _check_github_models() -> ServiceCheck:
    name, category = "GitHub Models", "llm"
    if not settings.github_token:
        return ServiceCheck(name=name, category=category, status="not_configured",
                            message="GITHUB_TOKEN not set in .env")
    try:
        import litellm
        t0 = time.monotonic()
        resp = await asyncio.wait_for(
            litellm.acompletion(
                model="openai/gpt-4o-mini",
                messages=[{"role": "user", "content": "Reply with the single word: OK"}],
                max_tokens=5,
                api_key=settings.github_token,
                api_base="https://models.inference.ai.azure.com",
            ),
            timeout=15,
        )
        ms = (time.monotonic() - t0) * 1000
        reply = resp.choices[0].message.content or ""
        return ServiceCheck(name=name, category=category, status="ok",
                            message=f"Connected — model responded: '{reply.strip()}'",
                            latency_ms=round(ms, 1),
                            detail={"model": "openai/gpt-4o-mini", "base": "models.inference.ai.azure.com"})
    except asyncio.TimeoutError:
        return ServiceCheck(name=name, category=category, status="error",
                            message="Timeout after 15 s — check GITHUB_TOKEN or model access")
    except Exception as exc:
        return ServiceCheck(name=name, category=category, status="error", message=str(exc)[:120])


async def _check_telegram() -> ServiceCheck:
    name, category = "Telegram Bot", "messaging"
    if not settings.telegram_bot_token:
        return ServiceCheck(name=name, category=category, status="not_configured",
                            message="TELEGRAM_BOT_TOKEN not set in .env")
    try:
        t0 = time.monotonic()
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"https://api.telegram.org/bot{settings.telegram_bot_token}/getMe"
            )
        ms = (time.monotonic() - t0) * 1000

        if resp.status_code == 200:
            data = resp.json().get("result", {})
            username = data.get("username", "unknown")
            bot_name = data.get("first_name", "")
            return ServiceCheck(name=name, category=category, status="ok",
                                message=f"@{username} ({bot_name}) — token valid",
                                latency_ms=round(ms, 1),
                                detail={"username": username, "bot_name": bot_name})
        else:
            body = resp.json()
            return ServiceCheck(name=name, category=category, status="error",
                                message=f"HTTP {resp.status_code} — {body.get('description', 'invalid token')}")
    except Exception as exc:
        return ServiceCheck(name=name, category=category, status="error", message=str(exc)[:120])


async def _check_yfinance() -> ServiceCheck:
    name, category = "yfinance / NSE Data", "data"
    try:
        import yfinance as yf
        from functools import partial

        t0 = time.monotonic()
        loop = asyncio.get_event_loop()
        fi = await asyncio.wait_for(
            loop.run_in_executor(None, partial(lambda: yf.Ticker("RELIANCE.NS").fast_info)),
            timeout=20,
        )
        ms = (time.monotonic() - t0) * 1000
        ltp = getattr(fi, "last_price", None)

        if ltp:
            return ServiceCheck(name=name, category=category, status="ok",
                                message=f"RELIANCE.NS last price: ₹{ltp:,.2f}",
                                latency_ms=round(ms, 1))
        return ServiceCheck(name=name, category=category, status="error",
                            message="Fetched but no price returned — Yahoo Finance may be rate-limiting")
    except asyncio.TimeoutError:
        return ServiceCheck(name=name, category=category, status="error",
                            message="Timeout after 20 s — Yahoo Finance unreachable")
    except Exception as exc:
        return ServiceCheck(name=name, category=category, status="error", message=str(exc)[:120])


async def _check_kite() -> ServiceCheck:
    name, category = "Zerodha Kite Connect", "data"

    if settings.data_provider != DataProvider.KITE:
        return ServiceCheck(name=name, category=category, status="skipped",
                            message="DATA_PROVIDER=yfinance — switch to 'kite' in .env to enable")

    if not settings.kite_api_key or not settings.kite_access_token:
        return ServiceCheck(name=name, category=category, status="not_configured",
                            message="KITE_API_KEY or KITE_ACCESS_TOKEN not set in .env")
    try:
        from kiteconnect import KiteConnect

        t0 = time.monotonic()
        loop = asyncio.get_event_loop()

        def _connect():
            kite = KiteConnect(api_key=settings.kite_api_key)
            kite.set_access_token(settings.kite_access_token)
            return kite.profile()

        profile = await asyncio.wait_for(loop.run_in_executor(None, _connect), timeout=10)
        ms = (time.monotonic() - t0) * 1000

        return ServiceCheck(name=name, category=category, status="ok",
                            message=f"Connected as {profile.get('user_name', 'unknown')} ({profile.get('email', '')})",
                            latency_ms=round(ms, 1))
    except asyncio.TimeoutError:
        return ServiceCheck(name=name, category=category, status="error",
                            message="Timeout — check access token (expires daily)")
    except Exception as exc:
        return ServiceCheck(name=name, category=category, status="error", message=str(exc)[:120])


async def _check_tradingview() -> ServiceCheck:
    name, category = "TradingView Webhook", "messaging"
    if not settings.tradingview_webhook_secret:
        return ServiceCheck(name=name, category=category, status="not_configured",
                            message="TRADINGVIEW_WEBHOOK_SECRET not set — webhooks will be rejected in production")
    return ServiceCheck(name=name, category=category, status="ok",
                        message="Webhook secret configured. Expose /webhooks/tradingview/alert publicly (e.g. via ngrok)",
                        detail={"endpoint": "/webhooks/tradingview/alert"})


async def _check_openclaw() -> ServiceCheck:
    name, category = "OpenClaw Gateway", "messaging"

    loop = asyncio.get_event_loop()

    def _probe():
        if not shutil.which("openclaw"):
            return "not_installed", "openclaw not found — run: npm install -g openclaw@latest", None
        try:
            ver_result = subprocess.run(
                ["openclaw", "--version"], capture_output=True, text=True, timeout=5
            )
            version = (ver_result.stdout + ver_result.stderr).strip().splitlines()[0] if (ver_result.stdout + ver_result.stderr).strip() else "unknown"
        except Exception:
            version = "installed"

        ps = subprocess.run(["pgrep", "-f", "openclaw"], capture_output=True, text=True)
        running = ps.returncode == 0
        return ("running" if running else "stopped", version, running)

    try:
        result = await asyncio.wait_for(loop.run_in_executor(None, _probe), timeout=8)
    except asyncio.TimeoutError:
        return ServiceCheck(name=name, category=category, status="error",
                            message="Probe timed out — check if Node.js is installed")

    state, version_or_msg, running = result

    if state == "not_installed":
        return ServiceCheck(name=name, category=category, status="not_configured",
                            message=version_or_msg)
    if running:
        return ServiceCheck(name=name, category=category, status="ok",
                            message=f"Gateway running — {version_or_msg}",
                            detail={"version": version_or_msg})
    return ServiceCheck(name=name, category=category, status="error",
                        message=f"Installed ({version_or_msg}) but gateway is not running — run: openclaw gateway")


# ─── Full health check endpoint ───────────────────────────────────────────────

@router.get("/full", response_model=FullHealthResponse)
async def full_health_check() -> FullHealthResponse:
    """
    Run health checks for all external services in parallel.
    Use this endpoint to verify configuration before starting analysis workflows.
    """
    logger.info("health.full_check.started")

    checks = await asyncio.gather(
        _check_database(),
        _check_lancedb(),
        _check_gemini(),
        _check_claude(),
        _check_github_models(),
        _check_telegram(),
        _check_yfinance(),
        _check_kite(),
        _check_tradingview(),
        _check_openclaw(),
        return_exceptions=True,
    )

    services: list[ServiceCheck] = []
    for result in checks:
        if isinstance(result, Exception):
            services.append(ServiceCheck(
                name="Unknown", category="infra", status="error",
                message=f"Check raised an exception: {result}"
            ))
        else:
            services.append(result)

    healthy = sum(1 for s in services if s.status == "ok")
    total = len(services)

    if healthy == total:
        overall = "healthy"
    elif healthy >= total * 0.5:
        overall = "degraded"
    else:
        overall = "unhealthy"

    logger.info("health.full_check.complete", overall=overall, healthy=healthy, total=total)

    return FullHealthResponse(
        overall=overall,
        healthy_count=healthy,
        total_count=total,
        services=services,
        checked_at=datetime.now(tz=timezone.utc),
    )
