from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.strategies.base_strategy import BaseStrategy


class OIBreakoutStrategy(BaseStrategy):
    """
    Options Open Interest (OI) + Price Breakout

    Uses Open Interest data to identify buildup patterns:
    - Long Buildup: price rising + OI rising → bullish
    - Short Covering: price rising + OI falling → bullish (but weaker)
    - Short Buildup: price falling + OI rising → bearish
    - Long Unwinding: price falling + OI falling → bearish (but weaker)

    Note: OI data is typically in the 'volume' column of F&O OHLCV data,
    or passed explicitly. For equity, uses volume as a proxy.
    """

    name = "OI + Price Breakout"
    timeframe = "swing"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=5):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        # Use OI column if available, else fall back to volume as proxy
        oi_col = "oi" if "oi" in data.columns else "volume"

        price_change = data["close"].iloc[-1] - data["close"].iloc[-2]
        oi_change = data[oi_col].iloc[-1] - data[oi_col].iloc[-2]

        price_rising = price_change > 0
        oi_rising = oi_change > 0

        last_close = data["close"].iloc[-1]

        if price_rising and oi_rising:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=0.8, timeframe=self.timeframe,
                rationale=f"Long buildup detected — price ↑ {price_change:.2f} and OI ↑ {oi_change:,.0f}. Strong bullish conviction.",
                metadata={"price_change": round(price_change, 2), "oi_change": int(oi_change), "pattern": "long_buildup"},
            )

        if price_rising and not oi_rising:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=0.5, timeframe=self.timeframe,
                rationale=f"Short covering — price ↑ {price_change:.2f} with OI ↓ {abs(oi_change):,.0f}. Weak bullish, shorts covering.",
                metadata={"price_change": round(price_change, 2), "oi_change": int(oi_change), "pattern": "short_covering"},
            )

        if not price_rising and oi_rising:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=0.8, timeframe=self.timeframe,
                rationale=f"Short buildup — price ↓ {abs(price_change):.2f} and OI ↑ {oi_change:,.0f}. Strong bearish conviction.",
                metadata={"price_change": round(price_change, 2), "oi_change": int(oi_change), "pattern": "short_buildup"},
            )

        return SignalResult(
            symbol=symbol, strategy=self.name, signal="SELL",
            strength=0.4, timeframe=self.timeframe,
            rationale=f"Long unwinding — price ↓ {abs(price_change):.2f} and OI ↓ {abs(oi_change):,.0f}. Longs exiting.",
            metadata={"price_change": round(price_change, 2), "oi_change": int(oi_change), "pattern": "long_unwinding"},
        )
