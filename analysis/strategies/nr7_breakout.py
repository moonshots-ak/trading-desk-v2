from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.strategies.base_strategy import BaseStrategy


class NR7BreakoutStrategy(BaseStrategy):
    """
    NR7 / Inside-Bar Volatility Breakout

    NR7 (Narrow Range 7): The current bar has the narrowest range (high - low)
    of the last 7 bars. This compression often precedes a strong directional move.

    Inside Bar: Current high < previous high AND current low > previous low.
    A breakout from inside bar signals continuation or reversal.

    Signal logic:
    - BUY  → NR7 bar detected AND current close breaks above prior high
    - SELL → NR7 bar detected AND current close breaks below prior low
    - HOLD → NR7 pattern without a confirmed breakout yet
    """

    name = "NR7 Volatility Breakout"
    timeframe = "swing"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=10):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        ranges = data["high"] - data["low"]
        current_range = ranges.iloc[-1]
        last_7_ranges = ranges.iloc[-7:]
        is_nr7 = current_range == last_7_ranges.min()

        current_close = data["close"].iloc[-1]
        prior_high = data["high"].iloc[-2]
        prior_low = data["low"].iloc[-2]

        if is_nr7:
            if current_close > prior_high:
                return SignalResult(
                    symbol=symbol, strategy=self.name, signal="BUY",
                    strength=0.7, timeframe=self.timeframe,
                    rationale=f"NR7 breakout — compressed range {current_range:.2f}. Close {current_close:.2f} above prior high {prior_high:.2f}.",
                    metadata={"current_range": round(current_range, 2), "prior_high": round(prior_high, 2), "prior_low": round(prior_low, 2)},
                )
            if current_close < prior_low:
                return SignalResult(
                    symbol=symbol, strategy=self.name, signal="SELL",
                    strength=0.7, timeframe=self.timeframe,
                    rationale=f"NR7 breakdown — compressed range {current_range:.2f}. Close {current_close:.2f} below prior low {prior_low:.2f}.",
                    metadata={"current_range": round(current_range, 2), "prior_high": round(prior_high, 2), "prior_low": round(prior_low, 2)},
                )
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="HOLD",
                strength=0.5, timeframe=self.timeframe,
                rationale=f"NR7 compression detected (range {current_range:.2f}). Awaiting directional breakout.",
                metadata={"current_range": round(current_range, 2)},
            )

        return SignalResult.neutral(
            symbol=symbol, strategy=self.name, timeframe=self.timeframe,
            rationale="No NR7 compression pattern detected in current bar.",
        )
