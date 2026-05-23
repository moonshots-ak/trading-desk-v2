from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

import pandas as pd


Interval = Literal["1m", "5m", "15m", "30m", "1h", "1d", "1wk", "1mo"]
Period = Literal["1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max"]


@dataclass
class Quote:
    symbol: str
    ltp: float          # Last traded price
    open: float
    high: float
    low: float
    close: float
    volume: int
    change: float       # Absolute change
    change_pct: float   # % change


class BaseProvider(ABC):
    """
    Abstract base class for all market data providers.

    All data access in TradingDesk must go through a BaseProvider subclass.
    Never import yfinance, kiteconnect, or any broker SDK outside of providers/.
    """

    @abstractmethod
    async def get_ohlcv(
        self,
        symbol: str,
        interval: Interval = "1d",
        period: Period = "1y",
    ) -> pd.DataFrame:
        """
        Fetch OHLCV data for a given symbol.

        Returns a DataFrame with columns: [open, high, low, close, volume]
        Index: DatetimeIndex (timezone-aware, IST preferred)
        Symbol convention: NSE → SYMBOL.NS, BSE → SYMBOL.BO
        """

    @abstractmethod
    async def get_quote(self, symbol: str) -> Quote:
        """Return the current market quote for a symbol."""

    @abstractmethod
    async def get_fundamentals(self, symbol: str) -> dict:
        """
        Return a dictionary of fundamental data fields.
        Expected keys (best-effort): pe_ratio, pb_ratio, eps, revenue, net_profit,
        debt_to_equity, roe, roce, market_cap, book_value, dividend_yield.
        """

    @abstractmethod
    async def search_symbols(self, query: str) -> list[dict]:
        """
        Search for symbols matching the query string.
        Returns list of dicts with keys: symbol, name, exchange.
        """
