from __future__ import annotations

import asyncio
from functools import partial
from typing import Any

import pandas as pd
import structlog

from data.providers.base_provider import BaseProvider, Interval, Period, Quote

logger = structlog.get_logger(__name__)

# kiteconnect is an optional dependency — only required when DATA_PROVIDER=kite
try:
    from kiteconnect import KiteConnect
    _KITE_AVAILABLE = True
except ImportError:
    _KITE_AVAILABLE = False


# Kite interval map: our internal → Kite API string
_INTERVAL_MAP: dict[str, str] = {
    "1m": "minute",
    "5m": "5minute",
    "15m": "15minute",
    "30m": "30minute",
    "1h": "60minute",
    "1d": "day",
    "1wk": "week",
}


class KiteProvider(BaseProvider):
    """
    Market data provider backed by Zerodha Kite Connect.

    Phase 2 provider. Requires KITE_API_KEY, KITE_API_SECRET, and KITE_ACCESS_TOKEN.
    Access token must be refreshed daily (Kite Connect limitation).
    """

    def __init__(self) -> None:
        if not _KITE_AVAILABLE:
            raise RuntimeError(
                "kiteconnect package is not installed. "
                "Run: pip install kiteconnect"
            )
        from config.settings import settings
        self._kite = KiteConnect(api_key=settings.kite_api_key)
        self._kite.set_access_token(settings.kite_access_token)

    async def get_ohlcv(
        self,
        symbol: str,
        interval: Interval = "1d",
        period: Period = "1y",
    ) -> pd.DataFrame:
        raise NotImplementedError(
            "KiteProvider.get_ohlcv is not yet implemented. "
            "Use YFinanceProvider for MVP. See docs/providers/kite.md for setup."
        )

    async def get_quote(self, symbol: str) -> Quote:
        raise NotImplementedError("KiteProvider.get_quote: Phase 2 — not yet implemented.")

    async def get_fundamentals(self, symbol: str) -> dict:
        raise NotImplementedError("KiteProvider.get_fundamentals: Phase 2 — not yet implemented.")

    async def search_symbols(self, query: str) -> list[dict]:
        raise NotImplementedError("KiteProvider.search_symbols: Phase 2 — not yet implemented.")
