from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.strategies.base_strategy import BaseStrategy


class CPRBreakoutStrategy(BaseStrategy):
    """
    Central Pivot Range (CPR) Breakout / Breakdown

    CPR consists of three levels calculated from the previous day's OHLC:
    - Pivot Point (PP) = (H + L + C) / 3
    - Bottom CPR (BC) = (H + L) / 2
    - Top CPR (TC) = (PP - BC) + PP

    A narrow CPR indicates a trending day ahead; a wide CPR suggests consolidation.

    Signal logic:
    - BUY  → current price breaks above TC of a narrow CPR with volume
    - SELL → current price breaks below BC of a narrow CPR with volume
    - HOLD → price is inside CPR range or CPR is wide
    """

    name = "CPR Breakout"
    timeframe = "intraday"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=2):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        prev = data.iloc[-2]
        prev_high, prev_low, prev_close = prev["high"], prev["low"], prev["close"]

        pp = (prev_high + prev_low + prev_close) / 3
        bc = (prev_high + prev_low) / 2
        tc = (pp - bc) + pp

        cpr_width_pct = abs(tc - bc) / pp * 100
        is_narrow = cpr_width_pct < 0.5  # Narrow CPR < 0.5% of pivot

        last_close = data["close"].iloc[-1]
        last_volume = data["volume"].iloc[-1]
        avg_volume = data["volume"].mean()
        volume_confirm = last_volume > avg_volume

        if last_close > tc and is_narrow and volume_confirm:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=0.75, timeframe=self.timeframe,
                rationale=f"Price {last_close:.2f} broke above narrow CPR Top {tc:.2f}. Trending day expected.",
                metadata={"pp": round(pp, 2), "bc": round(bc, 2), "tc": round(tc, 2), "cpr_width_pct": round(cpr_width_pct, 3)},
            )

        if last_close < bc and is_narrow and volume_confirm:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=0.75, timeframe=self.timeframe,
                rationale=f"Price {last_close:.2f} broke below narrow CPR Bottom {bc:.2f}. Bearish trending day.",
                metadata={"pp": round(pp, 2), "bc": round(bc, 2), "tc": round(tc, 2), "cpr_width_pct": round(cpr_width_pct, 3)},
            )

        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.2, timeframe=self.timeframe,
            rationale=f"Price {last_close:.2f} inside CPR [{bc:.2f} – {tc:.2f}] or CPR is wide ({cpr_width_pct:.2f}%).",
            metadata={"pp": round(pp, 2), "bc": round(bc, 2), "tc": round(tc, 2)},
        )
