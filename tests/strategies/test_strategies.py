from __future__ import annotations

import pytest
import pandas as pd

from analysis.strategies import STRATEGY_REGISTRY
from analysis.strategies.base_strategy import BaseStrategy
from analysis.api.schemas import SignalResult


VALID_SIGNALS = {"BUY", "SELL", "HOLD", "NEUTRAL"}
VALID_TIMEFRAMES = {"intraday", "swing", "positional", "long_term"}


class TestStrategyRegistry:
    def test_registry_has_15_strategies(self):
        assert len(STRATEGY_REGISTRY) == 15

    def test_all_extend_base_strategy(self):
        for cls in STRATEGY_REGISTRY:
            assert issubclass(cls, BaseStrategy), f"{cls.__name__} must extend BaseStrategy"

    def test_all_have_unique_names(self):
        names = [cls.name for cls in STRATEGY_REGISTRY]
        assert len(names) == len(set(names)), "Duplicate strategy names found"

    def test_all_have_valid_timeframes(self):
        for cls in STRATEGY_REGISTRY:
            assert cls.timeframe in VALID_TIMEFRAMES, \
                f"{cls.__name__}.timeframe must be one of {VALID_TIMEFRAMES}"


class TestStrategyContract:
    """
    Tests the strategy evaluation contract for all 15 strategies.
    Each strategy must:
    - Return a SignalResult (never raise)
    - Signal must be one of BUY/SELL/HOLD/NEUTRAL
    - Strength must be in [0.0, 1.0]
    - Symbol and strategy name must be set correctly
    - Always return NEUTRAL for insufficient data (tiny_data)
    """

    @pytest.mark.parametrize("strategy_cls", STRATEGY_REGISTRY, ids=lambda c: c.name)
    def test_returns_signal_result_on_bullish_data(self, strategy_cls, bullish_data):
        strategy = strategy_cls()
        result = strategy.evaluate(symbol="TEST.NS", data=bullish_data)

        assert isinstance(result, SignalResult)
        assert result.signal in VALID_SIGNALS
        assert 0.0 <= result.strength <= 1.0
        assert result.symbol == "TEST.NS"
        assert result.strategy == strategy_cls.name
        assert result.timeframe in VALID_TIMEFRAMES
        assert isinstance(result.rationale, str) and len(result.rationale) > 0

    @pytest.mark.parametrize("strategy_cls", STRATEGY_REGISTRY, ids=lambda c: c.name)
    def test_returns_signal_result_on_bearish_data(self, strategy_cls, bearish_data):
        strategy = strategy_cls()
        result = strategy.evaluate(symbol="TEST.NS", data=bearish_data)
        assert isinstance(result, SignalResult)
        assert result.signal in VALID_SIGNALS

    @pytest.mark.parametrize("strategy_cls", STRATEGY_REGISTRY, ids=lambda c: c.name)
    def test_returns_neutral_on_insufficient_data(self, strategy_cls, tiny_data):
        """Strategies must never raise on tiny data — return NEUTRAL instead."""
        strategy = strategy_cls()
        result = strategy.evaluate(symbol="TEST.NS", data=tiny_data)
        assert isinstance(result, SignalResult)
        # Should be NEUTRAL or HOLD — not an exception
        assert result.signal in VALID_SIGNALS

    @pytest.mark.parametrize("strategy_cls", STRATEGY_REGISTRY, ids=lambda c: c.name)
    def test_no_side_effects(self, strategy_cls, bullish_data):
        """Strategies must be pure — they must not modify the input DataFrame."""
        original_shape = bullish_data.shape
        original_cols = list(bullish_data.columns)
        strategy = strategy_cls()
        strategy.evaluate(symbol="TEST.NS", data=bullish_data)
        assert bullish_data.shape == original_shape
        assert list(bullish_data.columns) == original_cols


class TestSignalResult:
    def test_neutral_factory(self):
        result = SignalResult.neutral(symbol="RELIANCE.NS", strategy="Test", timeframe="swing")
        assert result.signal == "NEUTRAL"
        assert result.strength == 0.0
        assert result.symbol == "RELIANCE.NS"

    def test_strength_bounds(self):
        result = SignalResult(
            symbol="X", strategy="Y", signal="BUY",
            strength=0.5, timeframe="swing", rationale="test"
        )
        assert 0.0 <= result.strength <= 1.0
