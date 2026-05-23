from __future__ import annotations

from data.providers.base_provider import BaseProvider, Interval, Period, Quote


def get_provider() -> BaseProvider:
    """
    Factory: return the active data provider based on settings.DATA_PROVIDER.

    Usage:
        provider = get_provider()
        df = await provider.get_ohlcv("RELIANCE.NS", interval="1d", period="1y")
    """
    from config.settings import DataProvider, settings

    if settings.data_provider == DataProvider.KITE:
        from data.providers.kite_provider import KiteProvider
        return KiteProvider()

    # Default: yfinance
    from data.providers.yfinance_provider import YFinanceProvider
    return YFinanceProvider()


__all__ = ["BaseProvider", "Interval", "Period", "Quote", "get_provider"]
