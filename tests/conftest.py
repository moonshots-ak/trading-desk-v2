from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest


def make_ohlcv(
    n: int = 250,
    start_price: float = 1000.0,
    trend: float = 0.0003,   # slight uptrend per bar
    volatility: float = 0.012,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Generate synthetic OHLCV data for strategy testing.
    Returns a DataFrame matching the BaseProvider contract:
    columns [open, high, low, close, volume], DatetimeIndex ascending.
    """
    rng = np.random.default_rng(seed)
    dates = pd.date_range(end=datetime.utcnow(), periods=n, freq="D")

    # Geometric Brownian motion
    returns = rng.normal(trend, volatility, n)
    close = start_price * np.exp(np.cumsum(returns))

    high = close * (1 + rng.uniform(0.002, 0.015, n))
    low = close * (1 - rng.uniform(0.002, 0.015, n))
    open_ = close * (1 + rng.normal(0, 0.005, n))
    volume = rng.integers(500_000, 5_000_000, n).astype(float)

    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=dates,
    )


def make_bearish_ohlcv(n: int = 250) -> pd.DataFrame:
    return make_ohlcv(n=n, trend=-0.0004, seed=99)


def make_flat_ohlcv(n: int = 250) -> pd.DataFrame:
    return make_ohlcv(n=n, trend=0.0, volatility=0.003, seed=7)


@pytest.fixture
def bullish_data() -> pd.DataFrame:
    return make_ohlcv()


@pytest.fixture
def bearish_data() -> pd.DataFrame:
    return make_bearish_ohlcv()


@pytest.fixture
def flat_data() -> pd.DataFrame:
    return make_flat_ohlcv()


@pytest.fixture
def tiny_data() -> pd.DataFrame:
    """Fewer bars than any strategy minimum — should always return NEUTRAL."""
    return make_ohlcv(n=3)
