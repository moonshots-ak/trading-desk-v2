from __future__ import annotations

import asyncio
from functools import partial
from typing import Any

import pandas as pd
import structlog
import yfinance as yf

from data.providers.base_provider import BaseProvider, Interval, Period, Quote

logger = structlog.get_logger(__name__)


class YFinanceProvider(BaseProvider):
    """
    Market data provider backed by Yahoo Finance (yfinance).

    Suitable for research and MVP. For live trading, migrate to KiteProvider.
    NSE symbols must include the .NS suffix (e.g., RELIANCE.NS).
    BSE symbols must include the .BO suffix (e.g., RELIANCE.BO).
    """

    async def get_ohlcv(
        self,
        symbol: str,
        interval: Interval = "1d",
        period: Period = "1y",
    ) -> pd.DataFrame:
        logger.debug("yfinance.get_ohlcv", symbol=symbol, interval=interval, period=period)

        loop = asyncio.get_event_loop()
        df: pd.DataFrame = await loop.run_in_executor(
            None,
            partial(self._download_ohlcv, symbol, interval, period),
        )

        if df.empty:
            logger.warning("yfinance.empty_response", symbol=symbol)
            return df

        # Normalise column names to lowercase
        df.columns = [c.lower() for c in df.columns]
        df.index.name = "datetime"
        return df[["open", "high", "low", "close", "volume"]].dropna()

    def _download_ohlcv(self, symbol: str, interval: str, period: str) -> pd.DataFrame:
        ticker = yf.Ticker(symbol)
        return ticker.history(period=period, interval=interval, auto_adjust=True)

    async def get_quote(self, symbol: str) -> Quote:
        logger.debug("yfinance.get_quote", symbol=symbol)

        loop = asyncio.get_event_loop()
        info: dict[str, Any] = await loop.run_in_executor(
            None,
            partial(self._fetch_fast_info, symbol),
        )

        ltp = float(info.get("last_price") or info.get("regularMarketPrice") or 0)
        open_ = float(info.get("open") or info.get("regularMarketOpen") or 0)
        high = float(info.get("day_high") or info.get("regularMarketDayHigh") or 0)
        low = float(info.get("day_low") or info.get("regularMarketDayLow") or 0)
        prev_close = float(info.get("previous_close") or info.get("regularMarketPreviousClose") or 0)
        volume = int(info.get("last_volume") or info.get("regularMarketVolume") or 0)

        change = ltp - prev_close
        change_pct = (change / prev_close * 100) if prev_close else 0.0

        return Quote(
            symbol=symbol,
            ltp=ltp,
            open=open_,
            high=high,
            low=low,
            close=ltp,
            volume=volume,
            change=change,
            change_pct=change_pct,
        )

    def _fetch_fast_info(self, symbol: str) -> dict[str, Any]:
        ticker = yf.Ticker(symbol)
        # fast_info is a lightweight object; convert to dict safely
        fi = ticker.fast_info
        return {
            "last_price": getattr(fi, "last_price", None),
            "open": getattr(fi, "open", None),
            "day_high": getattr(fi, "day_high", None),
            "day_low": getattr(fi, "day_low", None),
            "previous_close": getattr(fi, "previous_close", None),
            "last_volume": getattr(fi, "last_volume", None),
        }

    async def get_fundamentals(self, symbol: str) -> dict:
        logger.debug("yfinance.get_fundamentals", symbol=symbol)

        loop = asyncio.get_event_loop()
        info: dict[str, Any] = await loop.run_in_executor(
            None,
            partial(self._fetch_info, symbol),
        )

        return {
            "pe_ratio": info.get("trailingPE"),
            "pb_ratio": info.get("priceToBook"),
            "eps": info.get("trailingEps"),
            "revenue": info.get("totalRevenue"),
            "net_profit": info.get("netIncomeToCommon"),
            "debt_to_equity": info.get("debtToEquity"),
            "roe": info.get("returnOnEquity"),
            "roce": info.get("returnOnAssets"),  # approximate
            "market_cap": info.get("marketCap"),
            "book_value": info.get("bookValue"),
            "dividend_yield": info.get("dividendYield"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "company_name": info.get("longName"),
        }

    def _fetch_info(self, symbol: str) -> dict[str, Any]:
        return yf.Ticker(symbol).info

    async def search_symbols(self, query: str) -> list[dict]:
        logger.debug("yfinance.search_symbols", query=query)

        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(
            None,
            partial(self._search, query),
        )
        return results

    def _search(self, query: str) -> list[dict]:
        try:
            results = yf.Search(query)
            quotes = getattr(results, "quotes", [])
            return [
                {
                    "symbol": q.get("symbol", ""),
                    "name": q.get("longname") or q.get("shortname", ""),
                    "exchange": q.get("exchange", ""),
                }
                for q in quotes
                if q.get("symbol")
            ]
        except Exception:
            return []
