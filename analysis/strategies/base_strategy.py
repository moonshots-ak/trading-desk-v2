from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from analysis.api.schemas import SignalResult, Timeframe


class BaseStrategy(ABC):
    """
    Abstract base class for all TradingDesk strategy evaluators.

    Rules:
    - Every strategy MUST extend this class.
    - evaluate() MUST return a SignalResult — never raise on bad/insufficient data.
      Return SignalResult.neutral() instead.
    - Strategies are pure functions over DataFrames: no I/O, no side effects.
    - Each strategy lives in its own file under analysis/strategies/.
    - Strategies are independently unit-testable.
    """

    #: Human-readable strategy name (used in reports and API routing)
    name: str = "Unnamed Strategy"

    #: Primary timeframe this strategy is designed for
    timeframe: "Timeframe" = "swing"

    @abstractmethod
    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> "SignalResult":
        """
        Evaluate the strategy on the given OHLCV DataFrame.

        Args:
            symbol: NSE/BSE symbol (e.g., RELIANCE.NS)
            data: DataFrame with columns [open, high, low, close, volume],
                  DatetimeIndex, sorted ascending.
            **kwargs: Optional overrides (e.g., orb_minutes=30)

        Returns:
            SignalResult with signal, strength, rationale, and metadata.
            Use SignalResult.neutral() when data is insufficient.
        """

    def _has_minimum_bars(self, data: pd.DataFrame, minimum: int = 20) -> bool:
        """Guard: ensure there are enough bars to compute the strategy."""
        return len(data) >= minimum
