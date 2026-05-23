from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.strategies.base_strategy import BaseStrategy


class PairsArbStrategy(BaseStrategy):
    """
    Pairs / Statistical Arbitrage Mean Reversion

    Compares the price ratio of two correlated securities (e.g., HDFCBANK vs ICICIBANK).
    When the ratio deviates significantly from its mean (z-score > 2), a reversion trade is expected.

    This strategy requires 'peer_data' to be passed via kwargs as a pd.DataFrame.
    If not provided, returns NEUTRAL.

    Signal logic:
    - BUY  (primary)  → z-score < -2 (primary is cheap relative to peer)
    - SELL (primary)  → z-score > +2 (primary is expensive relative to peer)
    - HOLD            → z-score within ±1.5
    """

    name = "Pairs Statistical Arb"
    timeframe = "swing"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        peer_data: pd.DataFrame | None = kwargs.get("peer_data")
        peer_symbol: str = kwargs.get("peer_symbol", "PEER")
        lookback: int = kwargs.get("lookback", 20)

        if peer_data is None or peer_data.empty:
            return SignalResult.neutral(
                symbol=symbol, strategy=self.name, timeframe=self.timeframe,
                rationale="peer_data not provided. Pass peer_data=DataFrame via kwargs.",
            )

        if not self._has_minimum_bars(data, minimum=lookback + 5):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        # Align both series on common dates
        primary = data["close"].tail(lookback + 5)
        peer = peer_data["close"].reindex(primary.index).dropna()
        primary = primary.reindex(peer.index)

        if len(primary) < lookback:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe,
                                        rationale="Insufficient aligned data for pairs analysis.")

        ratio = primary / peer
        mean = ratio.rolling(lookback).mean().iloc[-1]
        std = ratio.rolling(lookback).std().iloc[-1]

        if std == 0 or pd.isna(std):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        z_score = (ratio.iloc[-1] - mean) / std

        if z_score < -2:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=min(abs(z_score) / 4, 1.0), timeframe=self.timeframe,
                rationale=f"Z-score {z_score:.2f}: {symbol} is cheap vs {peer_symbol}. Mean reversion buy expected.",
                metadata={"z_score": round(z_score, 2), "ratio": round(ratio.iloc[-1], 4), "peer_symbol": peer_symbol},
            )

        if z_score > 2:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=min(abs(z_score) / 4, 1.0), timeframe=self.timeframe,
                rationale=f"Z-score {z_score:.2f}: {symbol} is expensive vs {peer_symbol}. Mean reversion sell expected.",
                metadata={"z_score": round(z_score, 2), "ratio": round(ratio.iloc[-1], 4), "peer_symbol": peer_symbol},
            )

        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.2, timeframe=self.timeframe,
            rationale=f"Z-score {z_score:.2f} within ±2 bounds. No pairs trade signal.",
            metadata={"z_score": round(z_score, 2), "peer_symbol": peer_symbol},
        )
