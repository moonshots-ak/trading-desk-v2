from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.indicators import bbands as calc_bbands
from analysis.strategies.base_strategy import BaseStrategy


class BollingerSqueezeStrategy(BaseStrategy):
    """
    Bollinger Band Squeeze Breakout

    Bollinger Bands narrow (squeeze) when volatility contracts.
    A subsequent expansion signals a directional move. The direction
    is determined by the momentum histogram (BBP) at the time of expansion.

    Signal logic:
    - BUY  → bands expand after squeeze AND price breaks above upper band
    - SELL → bands expand after squeeze AND price breaks below lower band
    - HOLD → squeeze still in progress or no expansion yet
    """

    name = "Bollinger Band Squeeze"
    timeframe = "swing"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=30):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        try:
            bb = calc_bbands(data["close"], length=20, std=2.0)
        except Exception:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        if bb is None or bb.empty:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        bandwidth = bb["bandwidth"]
        upper = bb["upper"].iloc[-1]
        lower = bb["lower"].iloc[-1]

        # Squeeze: bandwidth in lowest 20% of its recent history
        bw_min_20 = bandwidth.rolling(20).min().iloc[-1]
        bw_pct_20 = bandwidth.rolling(20).quantile(0.20).iloc[-1]
        prev_bw = bandwidth.iloc[-2]
        curr_bw = bandwidth.iloc[-1]

        was_squeezed = prev_bw <= bw_pct_20
        is_expanding = curr_bw > prev_bw
        last_close = data["close"].iloc[-1]

        if was_squeezed and is_expanding:
            if last_close > upper:
                return SignalResult(
                    symbol=symbol, strategy=self.name, signal="BUY",
                    strength=0.75, timeframe=self.timeframe,
                    rationale=f"BB squeeze ended — bands expanding. Price {last_close:.2f} broke above upper band {upper:.2f}.",
                    metadata={"bb_upper": round(upper, 2), "bb_lower": round(lower, 2), "bandwidth": round(curr_bw, 4)},
                )
            if last_close < lower:
                return SignalResult(
                    symbol=symbol, strategy=self.name, signal="SELL",
                    strength=0.75, timeframe=self.timeframe,
                    rationale=f"BB squeeze ended — bands expanding. Price {last_close:.2f} broke below lower band {lower:.2f}.",
                    metadata={"bb_upper": round(upper, 2), "bb_lower": round(lower, 2), "bandwidth": round(curr_bw, 4)},
                )
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="HOLD",
                strength=0.5, timeframe=self.timeframe,
                rationale="BB squeeze expanding but no band breakout yet. Watch for direction.",
                metadata={"bb_upper": round(upper, 2), "bb_lower": round(lower, 2)},
            )

        return SignalResult.neutral(
            symbol=symbol, strategy=self.name, timeframe=self.timeframe,
            rationale="No BB squeeze pattern active.",
        )
