from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.strategies.base_strategy import BaseStrategy


class ORBStrategy(BaseStrategy):
    """
    Opening Range Breakout (ORB)

    Identifies breakout above or below the opening range formed in the
    first N minutes (default: 15-minute ORB) of the trading session.
    Best for intraday trading on high-liquidity NSE stocks and NIFTY/BANKNIFTY.

    Signal logic:
    - BUY  → current price breaks above ORB high with volume confirmation
    - SELL → current price breaks below ORB low with volume confirmation
    - HOLD → price is inside the range
    """

    name = "Opening Range Breakout (ORB)"
    timeframe = "intraday"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=20):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        orb_bars: int = kwargs.get("orb_bars", 3)  # first N bars = opening range

        orb_high = data["high"].iloc[:orb_bars].max()
        orb_low = data["low"].iloc[:orb_bars].min()
        last_close = data["close"].iloc[-1]
        avg_volume = data["volume"].mean()
        last_volume = data["volume"].iloc[-1]
        volume_confirm = last_volume > avg_volume * 1.2

        if last_close > orb_high and volume_confirm:
            strength = min((last_close - orb_high) / (orb_high * 0.01), 1.0)
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=round(strength, 2), timeframe=self.timeframe,
                rationale=f"Price {last_close:.2f} broke above ORB high {orb_high:.2f} with volume confirmation.",
                metadata={"orb_high": orb_high, "orb_low": orb_low, "orb_bars": orb_bars},
            )

        if last_close < orb_low and volume_confirm:
            strength = min((orb_low - last_close) / (orb_low * 0.01), 1.0)
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=round(strength, 2), timeframe=self.timeframe,
                rationale=f"Price {last_close:.2f} broke below ORB low {orb_low:.2f} with volume confirmation.",
                metadata={"orb_high": orb_high, "orb_low": orb_low, "orb_bars": orb_bars},
            )

        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.3, timeframe=self.timeframe,
            rationale=f"Price {last_close:.2f} is inside the opening range [{orb_low:.2f} – {orb_high:.2f}].",
            metadata={"orb_high": orb_high, "orb_low": orb_low},
        )
