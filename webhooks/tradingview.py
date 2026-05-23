from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

import structlog
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from config.settings import settings

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/tradingview", tags=["webhooks"])


class TradingViewAlert(BaseModel):
    """Schema for TradingView webhook alert payloads."""
    symbol: str
    action: str                     # buy | sell | close | alert
    price: float | None = None
    strategy: str | None = None     # Pine Script strategy name
    timeframe: str | None = None
    message: str | None = None      # Free-form alert message
    passphrase: str | None = None   # Shared secret for verification


def _verify_signature(payload: bytes, signature: str | None) -> bool:
    """Verify TradingView webhook using HMAC-SHA256."""
    if not settings.tradingview_webhook_secret:
        # Secret not configured — warn but allow in development
        if settings.is_development:
            return True
        logger.warning("tradingview.webhook_secret_not_set")
        return False

    expected = hmac.new(
        settings.tradingview_webhook_secret.encode(),
        payload,
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected, signature or ""):
        return False
    return True


def _verify_passphrase(alert: TradingViewAlert) -> bool:
    """Verify the passphrase embedded in the alert payload."""
    if not settings.tradingview_webhook_secret:
        return settings.is_development

    if not alert.passphrase:
        return False

    return hmac.compare_digest(alert.passphrase, settings.tradingview_webhook_secret)


@router.post("/alert")
async def receive_alert(
    request: Request,
    x_tradingview_signature: str | None = Header(default=None),
) -> dict[str, Any]:
    """
    Receive a TradingView Pine Script alert webhook.

    Security: Verifies the alert passphrase embedded in the JSON body.
    TradingView does not send HMAC headers by default, so passphrase verification
    in the JSON body is the recommended approach for alert webhooks.

    Set the alert message template in TradingView as:
    {
      "symbol": "{{ticker}}",
      "action": "buy",
      "price": {{close}},
      "strategy": "MyStrategy",
      "timeframe": "{{interval}}",
      "passphrase": "YOUR_WEBHOOK_SECRET"
    }
    """
    body = await request.body()

    try:
        payload_dict = json.loads(body)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    try:
        alert = TradingViewAlert(**payload_dict)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid alert schema: {exc}") from exc

    # Security: verify passphrase
    if not _verify_passphrase(alert):
        logger.warning("tradingview.unauthorized_alert", symbol=alert.symbol)
        raise HTTPException(status_code=401, detail="Unauthorized: invalid passphrase")

    logger.info(
        "tradingview.alert_received",
        symbol=alert.symbol,
        action=alert.action,
        price=alert.price,
        strategy=alert.strategy,
    )

    # Normalise symbol for NSE (append .NS if no suffix)
    symbol = alert.symbol
    if not ("." in symbol):
        symbol = f"{symbol}.NS"

    # Trigger async analysis (fire and forget — do not block the webhook response)
    import asyncio
    asyncio.create_task(_process_alert(symbol=symbol, alert=alert))

    return {"status": "received", "symbol": symbol, "action": alert.action}


async def _process_alert(symbol: str, alert: TradingViewAlert) -> None:
    """
    Background task: trigger full analysis when a TradingView alert fires.
    Stores the report in memory and can send Telegram notification.
    """
    try:
        from analysis.collation import generate_report
        from analysis.api.schemas import CollationRequest
        from memory import store_report

        req = CollationRequest(symbol=symbol, include_fundamental=True, include_sector=True)
        report = await generate_report(req)

        report_dict = report.model_dump(mode="json")
        await store_report(symbol=symbol, report=report_dict)

        logger.info(
            "tradingview.analysis_complete",
            symbol=symbol,
            signal=report.final_signal,
            conviction=report.conviction,
        )
    except Exception as exc:
        logger.error("tradingview.analysis_error", symbol=symbol, error=str(exc))
